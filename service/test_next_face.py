"""Local Next face. Calls the shipped bin/guildops-face server."""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)

from service.test_local_service import _xlsx_book

ROOT = Path(__file__).resolve().parents[1]
FACE = ROOT / "face"
BIN = ROOT / "bin" / "guildops-face"
USAGE_FIXTURE = FACE / "lib" / "data" / "usage-fixture.json"
PERIOD_BOUNDS = {
    "1d": ("2026-11-23", "2026-11-23"),
    "7d": ("2026-11-17", "2026-11-23"),
    "30d": ("2026-10-25", "2026-11-23"),
}

MEMBER_FORBIDDEN = (
    'id="tonight"',
    'id="connect"',
    'id="approve-desk"',
    'id="split-preview"',
    'name="sale_minor"',
    'name="participant"',
    'name="split_method"',
    "내판가",
)


def _visible(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _chunk(html: str, element_id: str) -> str:
    marker = f'id="{element_id}"'
    at = html.find(marker)
    if at < 0:
        return ""
    tag_start = html.rfind("<", 0, at)
    tag_match = re.match(r"<([a-zA-Z0-9]+)", html[tag_start:])
    if not tag_match:
        return ""
    tag = tag_match.group(1)
    open_idx = html.find(">", at) + 1
    depth = 1
    index = open_idx
    open_pat = re.compile(rf"<{tag}\b", re.I)
    close_pat = re.compile(rf"</{tag}>", re.I)
    while index < len(html) and depth:
        nxt_open = open_pat.search(html, index)
        nxt_close = close_pat.search(html, index)
        if not nxt_close:
            return html[open_idx:]
        if nxt_open and nxt_open.start() < nxt_close.start():
            depth += 1
            index = nxt_open.end()
            continue
        depth -= 1
        if depth == 0:
            return html[open_idx : nxt_close.start()]
        index = nxt_close.end()
    return html[open_idx:]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class NextFaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        env = os.environ.copy()
        env["NEXT_TELEMETRY_DISABLED"] = "1"
        env["GUILDOPS_FACE_PORT"] = str(cls.port)
        cls.convert_dir = tempfile.TemporaryDirectory()
        env["GUILDOPS_CONVERT_DB"] = str(Path(cls.convert_dir.name) / "convert.sqlite")
        env["GUILDOPS_FACE_LIVE"] = "0"
        env["GUILDOPS_FACE_BACKEND"] = "fixture"
        env["GUILDOPS_FACE_DEV_ROLE"] = "1"
        env["GUILDOPS_SCREENSHOT_BACKEND"] = "fake"
        if not (FACE / "node_modules" / "next").exists():
            subprocess.check_call(["npm", "install"], cwd=FACE, env=env)
        subprocess.check_call(["npm", "run", "build"], cwd=FACE, env=env)
        cls.log = open("/tmp/guildops-face-test.log", "w", encoding="utf-8")
        cls.proc = subprocess.Popen(
            [str(BIN), "start"],
            cwd=ROOT,
            env=env,
            stdout=cls.log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        cls._wait_ready()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "proc", None) and cls.proc.poll() is None:
            os.killpg(cls.proc.pid, signal.SIGTERM)
            try:
                cls.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(cls.proc.pid, signal.SIGKILL)
        if getattr(cls, "log", None):
            cls.log.close()
        if getattr(cls, "convert_dir", None):
            cls.convert_dir.cleanup()

    @classmethod
    def _wait_ready(cls):
        for _ in range(80):
            if cls.proc.poll() is not None:
                cls.log.flush()
                raise RuntimeError((Path("/tmp/guildops-face-test.log").read_text(encoding="utf-8"))[-2000:])
            try:
                with urllib.request.urlopen(cls.base + "/health", timeout=0.5) as res:
                    if res.status == 200 and res.read().decode().strip() == "ok":
                        return
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                pass
            import time

            time.sleep(0.25)
        raise RuntimeError("next face did not become ready")

    def _headers(self, path: str) -> dict[str, str]:
        return {"Origin": self.base, "Referer": self.base + path}

    def get(self, path: str) -> str:
        with urllib.request.urlopen(self.base + path, timeout=10) as res:
            self.assertEqual(res.status, 200)
            return res.read().decode()

    def get_status(self, path: str, cookie: str = "") -> tuple[int, str]:
        request = urllib.request.Request(self.base + path)
        if cookie:
            request.add_header("Cookie", cookie)
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=10) as res:
                return res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            return err.code, body

    def _cookie_named(self, headers, names: tuple[str, ...]) -> str:
        raw = []
        if hasattr(headers, "get_all"):
            raw = headers.get_all("Set-Cookie") or headers.get_all("set-cookie") or []
        if not raw:
            value = headers.get("Set-Cookie") or headers.get("set-cookie") or ""
            raw = [value] if value else []
        for item in raw:
            for part in item.split(";"):
                piece = part.strip()
                if any(piece.startswith(name + "=") for name in names):
                    return piece
        return ""

    def _session_cookie(self, headers) -> str:
        return self._cookie_named(headers, ("go_session", "__Host-go_session"))

    def _invite_cookie(self, headers) -> str:
        return self._cookie_named(headers, ("go_invite", "__Host-go_invite"))

    def redeem_invite(self, token: str) -> tuple[int, str, str]:
        opener = urllib.request.build_opener(_NoRedirect)
        get_req = urllib.request.Request(self.base + "/invite/" + token)
        try:
            with opener.open(get_req, timeout=10) as res:
                get_body = res.read().decode()
                get_headers = res.headers
        except urllib.error.HTTPError as err:
            get_body = err.read().decode()
            get_headers = err.headers
            err.close()
        self.assertNotIn(token, get_body)
        invite_cookie = self._invite_cookie(get_headers)
        headers = self._headers("/invite")
        if invite_cookie:
            headers["Cookie"] = invite_cookie
        post_req = urllib.request.Request(
            self.base + "/invite",
            data=urllib.parse.urlencode({}).encode(),
            headers=headers,
        )
        try:
            with opener.open(post_req, timeout=10) as res:
                return res.status, self._session_cookie(res.headers), res.headers.get("Location") or ""
        except urllib.error.HTTPError as err:
            cookie = self._session_cookie(err.headers)
            location = err.headers.get("Location") or ""
            code = err.code
            err.close()
            return code, cookie, location

    def post(self, path: str, form: dict) -> str:
        data = urllib.parse.urlencode(form, doseq=True).encode()
        request = urllib.request.Request(self.base + path, data=data, headers=self._headers(path))
        with urllib.request.urlopen(request, timeout=10) as res:
            self.assertEqual(res.status, 200)
            return res.read().decode()

    def post_multipart(self, path: str, fields: dict, files: dict) -> str:
        code, body = self.post_multipart_status(path, fields, files)
        self.assertEqual(code, 200)
        return body

    def post_multipart_status(self, path: str, fields: dict, files: dict) -> tuple[int, str]:
        boundary = "----GuildOpsTestBoundary"
        chunks: list[bytes] = []
        for key, value in fields.items():
            chunks.append(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                    f"{value}\r\n"
                ).encode()
            )
        for key, (filename, data, content_type) in files.items():
            chunks.append(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'
                    f"Content-Type: {content_type}\r\n\r\n"
                ).encode()
                + data
                + b"\r\n"
            )
        chunks.append(f"--{boundary}--\r\n".encode())
        headers = self._headers(path)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        request = urllib.request.Request(self.base + path, data=b"".join(chunks), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=20) as res:
                return res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            return err.code, body

    def post_status(self, path: str, form: dict) -> tuple[int, str]:
        data = urllib.parse.urlencode(form, doseq=True).encode()
        request = urllib.request.Request(self.base + path, data=data, headers=self._headers(path))
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            return err.code, body

    def _assert_chrome(self, page: str):
        self.assertIn('id="topbar"', page)
        self.assertIn('id="area-nav"', page)
        nav = _chunk(page, "area-nav")
        self.assertIn("내 현황", nav)
        self.assertIn("길드관리", nav)
        self.assertIn("은행관리", nav)
        self.assertIn("기타메모", nav)
        self.assertIn('id="period"', page)
        period = _chunk(page, "period")
        self.assertIn("1일", period)
        self.assertIn("7일", period)
        self.assertIn("1달", period)
        self.assertIn('id="range"', page)
        self.assertIn('id="chat-launcher"', page)
        self.assertIn("왜 이 숫자예요?", page)

    def _assert_member_safe(self, page: str):
        for token in MEMBER_FORBIDDEN:
            self.assertNotIn(token, page)
        chips = _chunk(page, "my-chips")
        if chips:
            self.assertNotIn("100", chips)

    def test_entry_lists_roles_without_amounts(self):
        home = _visible(self.get("/"))
        self.assertIn("구성원으로 들어가요", home)
        self.assertIn("총무로 들어가요", home)
        self.assertIn("승인자로 들어가요", home)
        self.assertIn("Discord 로그인은 없어요", home)
        self.assertNotIn('id="my-chips"', home)
        self.assertNotIn("내 몫", home)
        self.assertNotIn("내 은행", home)

    def test_discord_login_returns_home(self):
        opener = urllib.request.build_opener(_NoRedirect)
        request = urllib.request.Request(self.base + "/login/discord")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            opener.open(request, timeout=10)
        caught.exception.close()
        self.assertEqual(caught.exception.code, 302)
        location = caught.exception.headers["Location"]
        self.assertTrue(location.endswith("/"), location)

    def test_member_home_has_status_and_no_forms(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        self._assert_chrome(member)
        self._assert_member_safe(member)
        self.assertIn('id="my-chips"', member)
        chips = _chunk(member, "my-chips")
        self.assertIn("기간 내 몫", chips)
        self.assertIn("내 은행", chips)
        self.assertIn("기간 내 참여", chips)
        self.assertIn("진행 중 입찰", chips)
        self.assertIn("33", chips)
        self.assertIn("120", chips)
        self.assertIn('id="my-raids"', member)
        self.assertIn('id="my-items"', member)
        self.assertIn('id="my-bank"', member)
        combat = re.search(r'id="combat"[^>]*>(.*?)</p>', member, re.S)
        self.assertIsNotNone(combat)
        self.assertEqual(combat.group(1).strip(), "전투력 · 아직 연결 전")
        self.assertNotIn("0", combat.group(1))
        self.assertIn("이 줄로 물어요", member)
        self.assertIn('id="chat-form"', member)
        self.assertNotIn('id="bank-table"', member)
        self.assertNotIn("게릴라쟁", member)
        self.assertNotIn("출석✅", member)
        rng = re.search(r'id="range"[^>]*>(.*?)</span>', member, re.S)
        self.assertIsNotNone(rng)
        self.assertEqual(rng.group(1).strip(), "2026-11-17 – 2026-11-23")
        self.assertRegex(_chunk(member, "period"), r'aria-current="true"[^>]*>7일|>7일</a>')

    def test_member_any_area_period_hides_operator_forms(self):
        areas = ["home", "guild", "bank", "memo", "raid", "intake", "rules", "power", "approve"]
        periods = ["1d", "7d", "30d"]
        tabs = {
            "guild": ["roster", "raids", "contribution", "source"],
            "bank": ["split", "sales", "ledger", "support", "checks", "warehouse"],
        }
        for area in areas:
            for period in periods:
                page = _visible(self.get(f"/g/g-zeus?role=member&area={area}&period={period}"))
                self._assert_chrome(page)
                self._assert_member_safe(page)
                if area in {"raid", "intake", "rules", "power", "approve"}:
                    self.assertIn('id="my-chips"', page)
                for tab in tabs.get(area, [""]):
                    extra = f"&tab={tab}" if tab else ""
                    tab_page = _visible(self.get(f"/g/g-zeus?role=member&area={area}&period={period}{extra}"))
                    self._assert_member_safe(tab_page)

    def test_home_and_bank_do_not_share_lists(self):
        home = self.get("/g/g-zeus?role=member&area=home")
        bank = self.get("/g/g-zeus?role=member&area=bank")
        self.assertIn('id="my-raids"', home)
        self.assertNotIn('id="bank-table"', home)
        self.assertIn('id="bank-table"', bank)
        self.assertNotIn('id="my-raids"', bank)
        self.assertNotIn('id="tonight"', bank)
        via_bank = self.get("/g/g-zeus/bank?role=member")
        via_raid = self.get("/g/g-zeus/raid?role=member")
        self.assertIn('id="bank-table"', via_bank)
        self.assertNotIn('id="my-raids"', via_bank)
        self.assertIn('id="raid-log"', via_raid)
        self.assertNotIn('id="bank-table"', via_raid)

    def test_guild_tabs_sort_and_missing_combat(self):
        roster = self.get("/g/g-zeus?role=member&area=guild&tab=roster")
        contribution = self.get("/g/g-zeus?role=member&area=guild&tab=contribution")
        raids = self.get("/g/g-zeus?role=member&area=guild&tab=raids")
        source = self.get("/g/g-zeus?role=member&area=guild&tab=source")
        self.assertIn('id="roster-table"', roster)
        self.assertIn("synthetic-alpha", roster)
        self.assertIn("아직 연결 전", roster)
        self.assertIn("투력순", roster)
        self.assertIn("참여율순", roster)
        self.assertNotIn('id="bank-table"', roster)
        table = _chunk(roster, "roster-table")
        self.assertNotRegex(table, r">0<")
        self.assertIn('id="contribution-table"', contribution)
        self.assertNotIn('id="bank-table"', contribution)
        self.assertNotRegex(contribution, r">0<")
        self.assertIn('id="raid-log"', raids)
        self.assertIn('id="source-sheets"', source)
        attend = _chunk(self.get("/g/g-zeus?role=member&area=guild&tab=roster&sort=attend"), "roster-table")
        self.assertLess(attend.index("synthetic-bravo"), attend.index("synthetic-alpha"))
        power = _chunk(self.get("/g/g-zeus?role=member&area=guild&tab=roster&sort=power"), "roster-table")
        self.assertLess(power.index("synthetic-alpha"), power.index("synthetic-charlie"))

    def test_bank_tabs_and_check_copy(self):
        split = self.get("/g/g-zeus?role=member&area=bank&tab=split")
        checks = self.get("/g/g-zeus?role=member&area=bank&tab=checks")
        self.assertIn('id="bank-table"', split)
        self.assertIn("계산됨", split)
        self.assertIn("승인 대기", split)
        self.assertIn("반영됨", split)
        self.assertNotIn('id="my-raids"', split)
        self.assertNotIn('id="tonight"', split)
        self.assertIn('id="checks"', checks)
        self.assertIn("검산은 원장이 아니에요", checks)

    def test_memo_has_list_and_review_without_amounts(self):
        memo = self.get("/g/g-zeus?role=member&area=memo")
        self.assertIn('id="memo-list"', memo)
        self.assertIn('id="review"', memo)
        review = _chunk(memo, "review")
        self.assertNotIn("33", review)
        self.assertNotIn("120", review)
        self.assertNotIn("100", review)

    def test_period_switch_keeps_posted_chip_and_filters_rows(self):
        d7 = _visible(self.get("/g/g-zeus?role=member&period=7d"))
        d1 = _visible(self.get("/g/g-zeus?role=member&period=1d"))
        d30 = _visible(self.get("/g/g-zeus?role=member&period=30d"))
        self.assertEqual(_chunk(d7, "range").strip(), "2026-11-17 – 2026-11-23")
        self.assertEqual(_chunk(d1, "range").strip(), "2026-11-23")
        self.assertEqual(_chunk(d30, "range").strip(), "2026-10-25 – 2026-11-23")
        self.assertEqual(_chunk(d7, "my-chips").count("33"), _chunk(d1, "my-chips").count("33"))
        self.assertIn("120", _chunk(d7, "my-chips"))
        self.assertIn("120", _chunk(d1, "my-chips"))
        self.assertIn("120", _chunk(d30, "my-chips"))
        self.assertNotIn("100", _chunk(d1, "my-chips"))
        self.assertNotIn("100", _chunk(d7, "my-chips"))
        raids7 = _chunk(d7, "my-raids")
        raids1 = _chunk(d1, "my-raids")
        self.assertIn("일 침공", raids1)
        self.assertNotIn("월 침공", raids1)
        self.assertIn("월 침공", raids7)
        self.assertIn("10월 침공", _chunk(d30, "my-raids"))
        self.assertNotIn("10월 침공", raids7)
        self._assert_member_safe(d1)
        self._assert_member_safe(d7)
        self._assert_member_safe(d30)

    def test_operator_raid_records_attendance_and_shows_draft_preview(self):
        operator = self.get("/g/g-zeus?role=operator&area=raid")
        self._assert_chrome(operator)
        self.assertIn('id="tonight"', operator)
        self.assertIn('id="screenshot-drop"', operator)
        self.assertIn("참여 사진", operator)
        self.assertIn("아이템 사진", operator)
        self.assertIn("사진 올리기", operator)
        self.assertIn('name="image"', operator)
        self.assertIn('accept="image/*"', operator)
        self.assertNotIn("스샷 읽기는 다음 단계에서 열려요", operator)
        self.assertIn("참석 명단이 본문", operator)
        self.assertIn("synthetic-bravo", operator)
        self.assertIn('name="sale_minor"', operator)
        self.assertIn('name="split_method"', operator)
        self.assertIn("엔빵", operator)
        self.assertIn("전투력", operator)
        self.assertIn("시트 공식", operator)
        self.assertIn("기타 %", operator)
        self.assertIn("이 시스템에 참석을 적어요", operator)
        self.assertNotIn('id="my-raids"', operator)
        self.assertNotIn('id="bank-table"', operator)
        body = self.post(
            "/g/g-zeus/tonight",
            {
                "role": "operator",
                "actor": "u-zeus-op",
                "sale_minor": "100",
                "split_method": "equal_split",
                "participant": ["c-bravo", "c-charlie"],
            },
        )
        tonight = _chunk(body, "tonight")
        self.assertTrue(tonight)
        self.assertIn("계산됨 · 승인 전", body)
        self.assertIn("50", tonight)
        self.assertIn("은행에 넣지 않아요", body)

    def test_member_tonight_post_is_refused_without_amounts(self):
        code, body = self.post_status("/g/g-zeus/tonight", {"role": "member", "sale_minor": "100"})
        self.assertEqual(code, 403)
        self.assertIn("이 세션은 이 작업을 할 수 없어요", body)
        self.assertNotIn("내 몫", body)
        self.assertNotIn('id="my-chips"', body)
        self.assertNotIn('id="bank-table"', body)

    def test_unconnected_operator_sees_connect_not_tonight(self):
        page = self.get("/g/g-zeus?role=operator&sheet=off")
        self.assertIn('id="connect"', page)
        self.assertIn("원본 칸은 바꾸지 않아요", page)
        self.assertNotIn('id="tonight"', page)
        member = self.get("/g/g-zeus?role=member&sheet=off")
        self.assertNotIn('id="connect"', member)
        self.assertIn('id="my-chips"', member)
        code, refused = self.post_status(
            "/g/g-zeus/connect",
            {"role": "member", "workbook_path": "synthetic-not-a-file"},
        )
        self.assertEqual(code, 403)
        self.assertNotIn("synthetic-not-a-file", refused)
        ignored = self.post(
            "/g/g-zeus/connect",
            {"role": "operator", "workbook_path": "synthetic-not-a-file"},
        )
        self.assertIn("이 면은 시트를 열지 않아요", ignored)
        self.assertNotIn("synthetic-not-a-file", ignored)

    def test_operator_rules_is_placeholder(self):
        rules = self.get("/g/g-zeus?role=operator&area=rules")
        self.assertIn("아직 열리지 않았어요", rules)
        self.assertNotIn('id="tonight"', rules)
        self.assertNotIn('name="sale_minor"', rules)
        self.assertNotIn("/tonight", rules)

    def test_operator_power_has_screenshot_drop(self):
        power = self.get("/g/g-zeus?role=operator&area=power")
        self.assertIn("전투력 올리기", power)
        self.assertIn('id="screenshot-drop"', power)
        self.assertIn("사진 올리기", power)
        self.assertIn("전투력 사진", power)
        self.assertNotIn("아직 열리지 않았어요", power)
        self.assertNotIn('id="connect"', power)
        self.assertNotIn('name="sale_minor"', power)
        self.assertNotIn("/connect", power)

    def test_operator_screenshot_read_and_confirm(self):
        page = self.post_multipart(
            "/g/g-zeus/screenshot",
            {"role": "operator", "kind_hint": "participation"},
            {"image": ("shot.png", TINY_PNG, "image/png")},
        )
        self.assertIn('id="screenshot-confirm"', page)
        self.assertIn("synthetic-alpha", page)
        self.assertNotIn("iVBORw0KGgo", page)
        confirmed = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "participation",
                "row_text": ["synthetic-alpha"],
                "row_name": ["synthetic-bravo"],
                "row_confidence": ["sure"],
                "sale_minor": "100",
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        self.assertIn("확인한 줄만 남겼어요", confirmed)
        self.assertIn("계산됨 · 승인 전", confirmed)

    def test_operator_combat_power_confirm_inserts_snapshots(self):
        first = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "combat_power",
                "row_text": ["synthetic-alpha 111"],
                "row_name": ["synthetic-alpha"],
                "row_power": ["111"],
                "row_confidence": ["sure"],
            },
        )
        self.assertIn("전투력 스냅샷을 남겼어요", first)
        second = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "combat_power",
                "row_text": ["synthetic-alpha 222"],
                "row_name": ["synthetic-alpha"],
                "row_power": ["222"],
                "row_confidence": ["sure"],
            },
        )
        self.assertIn("전투력 스냅샷을 남겼어요", second)
        power = self.get("/g/g-zeus?role=operator&area=power")
        self.assertIn("111", power)
        self.assertIn("222", power)

    def test_screenshot_pdf_is_rejected_before_read(self):
        code, body = self.post_multipart_status(
            "/g/g-zeus/screenshot",
            {"role": "operator", "kind_hint": "participation"},
            {"image": ("note.pdf", b"%PDF-1.4 synthetic", "application/pdf")},
        )
        self.assertEqual(code, 400)
        self.assertIn("이 파일은 사진이 아니에요", body)
        self.assertNotIn('id="screenshot-confirm"', body)

    def test_member_screenshot_post_is_refused(self):
        code, body = self.post_multipart_status(
            "/g/g-zeus/screenshot",
            {"role": "member", "kind_hint": "participation"},
            {"image": ("shot.png", TINY_PNG, "image/png")},
        )
        self.assertEqual(code, 403)
        self.assertNotIn("synthetic-alpha", body)
        self.assertNotIn('id="screenshot-confirm"', body)

    def test_operator_convert_loads_a_matching_workbook_without_names(self):
        nick = "synthetic-convert-nick"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "제우스 낭만연합 시트.xlsx"
            _xlsx_book(path, {"은행 총괄현황판": {"B6": nick, "C6": "10"}})
            page = self.post(
                "/g/g-zeus/connect",
                {"role": "operator", "workbook_path": str(path)},
            )
        self.assertIn("시트를 이 시스템으로 옮겼어요", page)
        self.assertIn("원장에는 넣지 않아요", page)
        self.assertIn("이 화면의 이름은 아직 합성이에요", page)
        self.assertNotIn(nick, page)
        self.assertNotIn("제우스 낭만연합", page)
        self.assertNotIn(str(path), page)

    def test_live_frame_maps_areas_and_keeps_checks_off_the_ledger(self):
        nick = "synthetic-live-nick"
        check = "synthetic-live-check"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "제우스 낭만연합 시트.xlsx"
            _xlsx_book(
                path,
                {
                    "은행 총괄현황판": {"B6": nick, "C6": "10"},
                    "7주차 정산내역": {"B2": check, "C2": "999"},
                },
            )
            self.post(
                "/g/g-zeus/connect",
                {"role": "operator", "workbook_path": str(path)},
            )
            member = _visible(self.get("/g/g-zeus?role=member&frame=1"))
            home = self.get("/g/g-zeus?role=member&frame=1&area=home")
            bank = self.get("/g/g-zeus?role=member&frame=1&area=bank")
            checks = self.get("/g/g-zeus?role=member&frame=1&area=bank&tab=checks")
            source = self.get("/g/g-zeus?role=member&frame=1&area=guild&tab=source")
            lords = _visible(self.get("/g/g-lords?role=member&frame=1"))
            hit = _visible(self.get("/g/g-hit?role=member&frame=1"))
            hit_bank = self.get("/g/g-hit?role=member&frame=1&area=bank")
        self._assert_chrome(member)
        self.assertIn('id="my-chips"', member)
        self.assertIn('id="my-raids"', member)
        self.assertNotIn(nick, member)
        self.assertNotIn(nick, home)
        self.assertNotIn(check, member)
        self.assertNotIn(check, home)
        self.assertNotIn('id="bank-table"', member)
        self.assertNotIn('id="tonight"', member)
        self.assertNotIn("내판가", member)
        self.assertNotIn("제우스 낭만연합", member)
        table = _chunk(bank, "bank-table")
        self.assertIn('id="bank-table"', bank)
        self.assertIn(nick, table)
        self.assertNotIn(check, table)
        self.assertNotIn(check, bank)
        self.assertNotIn('id="my-raids"', bank)
        self.assertIn("검산은 원장이 아니에요", checks)
        self.assertIn(check, checks)
        self.assertNotIn(check, _chunk(checks, "bank-table"))
        self.assertIn("원본 보기", source)
        self.assertIn("시트가 없어도 같은 틀이에요", lords)
        self.assertIn("내판 순번이라는 시트 이름이 없어요.", lords)
        self.assertNotIn("synthetic-alpha", lords)
        self.assertNotIn(nick, lords)
        self.assertIn("전투력 열이 없어요", hit)
        self.assertIn('id="tab-nav"', hit_bank)
        self.assertNotIn("지원", _chunk(hit_bank, "tab-nav"))

    def test_approver_desk_and_creator_cannot_approve(self):
        approver = self.get("/g/g-zeus?role=approver&area=approve")
        self._assert_chrome(approver)
        self.assertIn('id="approve-desk"', approver)
        self.assertIn("은행에 반영해요", approver)
        self.assertIn("초안을 만든 사람은 승인할 수 없어요", approver)
        self.assertIn("상태 초안", approver)
        self.assertNotIn('id="tonight"', approver)
        self.assertNotIn('name="sale_minor"', approver)
        self.assertNotIn('name="participant"', approver)
        same = self.post("/g/g-zeus/approve", {"role": "operator", "actor": "u-zeus-op"})
        self.assertIn("초안을 만든 사람은 승인할 수 없어요", same)
        self.assertIn("상태는 초안이에요", same)
        posted = self.post("/g/g-zeus/approve", {"role": "approver", "actor": "u-zeus-ap"})
        self.assertIn("은행에 반영했어요", posted)
        code, member = self.post_status("/g/g-zeus/approve", {"role": "member", "actor": "u-zeus-mem"})
        self.assertEqual(code, 403)
        self.assertNotIn('id="my-chips"', member)

    def test_chat_refuses_approval_and_answers_from_slots(self):
        refused = self.post(
            "/g/g-zeus/chat",
            {"role": "member", "tab": "week", "question": "이 금액 승인해 주세요"},
        )
        answer = re.search(r'id="chat-answer"[^>]*>(.*?)</p>', refused, re.S)
        self.assertIsNotNone(answer)
        self.assertIn("승인하지 않아요", answer.group(1))
        explained = self.post(
            "/g/g-zeus/chat",
            {"role": "member", "tab": "week", "question": "왜 이 숫자예요?"},
        )
        slot = re.search(r'id="chat-answer"[^>]*>(.*?)</p>', explained, re.S)
        self.assertIsNotNone(slot)
        self.assertIn("아직 연결 전", slot.group(1))
        self.assertIn("미체크", slot.group(1))

    def test_other_guild_has_no_zeus_amounts(self):
        page = self.get("/g/g-lords?role=member")
        self.assertIn("아직 이 면에 없어요", page)
        self.assertNotIn('id="my-chips"', page)
        self.assertNotIn("내 몫", page)

    def test_server_binds_loopback_only(self):
        listing = subprocess.check_output(
            ["lsof", "-nP", f"-iTCP:{self.port}", "-sTCP:LISTEN"],
            text=True,
        )
        self.assertIn(f"127.0.0.1:{self.port}", listing)

    def test_no_session_hides_non_demo_guild(self):
        code, body = self.get_status("/g/g-zeus")
        self.assertIn(code, {401, 302, 303, 307, 308})
        self.assertNotIn('id="my-chips"', body)
        self.assertNotIn("내 몫", body)
        self.assertNotIn("33", body)

    def test_demo_guild_is_readable_without_session_and_refuses_writes(self):
        page = _visible(self.get("/g/g-demo"))
        self.assertIn('id="my-chips"', page)
        self.assertNotIn('id="tonight"', page)
        code, body = self.post_status("/g/g-demo/tonight", {"role": "operator", "sale_minor": "100"})
        self.assertEqual(code, 403)
        self.assertNotIn('id="my-chips"', body)
        self.assertNotIn("33", body)

    def test_member_operator_posts_are_forbidden(self):
        for path in ("/g/g-zeus/tonight", "/g/g-zeus/connect", "/g/g-zeus/invites", "/g/g-zeus/approve"):
            code, body = self.post_status(path, {"role": "member", "sale_minor": "100", "invite_role": "member"})
            self.assertEqual(code, 403, path)
            self.assertNotIn('id="my-chips"', body)
            self.assertNotIn("33", body)
            self.assertNotIn("내 몫", body)

    def test_invite_is_one_time_and_sets_session_without_raw_token_in_redirect(self):
        created = self.post(
            "/g/g-zeus/invites",
            {"role": "operator", "invite_role": "member"},
        )
        self.assertIn('id="invite-card"', created)
        match = re.search(r"/invite/([A-Za-z0-9_-]+)", created)
        self.assertIsNotNone(match)
        token = match.group(1)
        code, cookie, location = self.redeem_invite(token)
        self.assertIn(code, {302, 303, 307})
        self.assertTrue(
            cookie.startswith("go_session=") or cookie.startswith("__Host-go_session="),
            cookie,
        )
        self.assertNotIn(token, cookie)
        self.assertNotIn(token, location)
        self.assertTrue("/g/g-zeus" in location, location)
        code, body = self.get_status("/invite/" + token)
        self.assertEqual(code, 200)
        self.assertNotIn(token, body)
        self.assertIn("이 길드에 들어가요", body)
        refused, refused_body = self.post_status("/invite", {})
        self.assertEqual(refused, 403)
        self.assertNotIn(token, refused_body)
        code, cookie2, _location = self.redeem_invite(token)
        self.assertEqual(code, 403)
        self.assertFalse(cookie2)

    def test_session_cookie_cannot_read_another_guild(self):
        created = self.post(
            "/g/g-zeus/invites",
            {"role": "operator", "invite_role": "member"},
        )
        token = re.search(r"/invite/([A-Za-z0-9_-]+)", created).group(1)
        code, cookie, location = self.redeem_invite(token)
        self.assertIn(code, {302, 303, 307})
        self.assertTrue(
            cookie.startswith("go_session=") or cookie.startswith("__Host-go_session="),
            cookie,
        )
        self.assertTrue("/g/g-zeus" in location, location)
        code, body = self.get_status("/g/g-lords", cookie=cookie)
        self.assertEqual(code, 404)
        self.assertNotIn("33", body)
        self.assertNotIn("120", body)
        self.assertNotIn('id="my-chips"', body)

    def test_logout_revokes_session(self):
        created = self.post(
            "/g/g-zeus/invites",
            {"role": "operator", "invite_role": "member"},
        )
        token = re.search(r"/invite/([A-Za-z0-9_-]+)", created).group(1)
        code, cookie, location = self.redeem_invite(token)
        self.assertIn(code, {302, 303, 307})
        self.assertTrue(
            cookie.startswith("go_session=") or cookie.startswith("__Host-go_session="),
            cookie,
        )
        data = urllib.parse.urlencode({}).encode()
        headers = self._headers("/logout")
        headers["Cookie"] = cookie
        logout = urllib.request.Request(
            self.base + "/logout",
            data=data,
            headers=headers,
        )
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            opener.open(logout, timeout=10)
        except urllib.error.HTTPError:
            pass
        code, body = self.get_status("/g/g-zeus", cookie=cookie)
        self.assertIn(code, {401, 403, 200})
        if code == 200:
            self.assertNotIn('id="my-chips"', body)
        else:
            self.assertNotIn('id="my-chips"', body)
            self.assertNotIn("33", body)

    def test_security_headers_and_period_prefetch(self):
        with urllib.request.urlopen(self.base + "/g/g-demo", timeout=10) as res:
            headers = {k.lower(): v for k, v in res.headers.items()}
            body = res.read().decode()
        self.assertIn("frame-ancestors 'none'", headers.get("content-security-policy", ""))
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertIn("camera=()", headers.get("permissions-policy", ""))
        self.assertIn("max-age=63072000", headers.get("strict-transport-security", ""))
        self.assertTrue(
            '"prefetch":false' in body or '\\"prefetch\\":false' in body,
            "period/tab links should carry prefetch false in the RSC payload",
        )

    def test_shipped_css_uses_v07_tokens(self):
        member = self.get("/g/g-zeus?role=member")
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', member)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = css.replace(" ", "").lower()
        self.assertIn("--r-card:12px", compact)
        self.assertIn("--accent:#5c7ba8", compact)
        self.assertNotIn("#1f8f45", compact)
        self.assertNotIn("#d64545", compact)
        self.assertNotRegex(css, r"\.plate[\s,{:]")
        self.assertNotIn("#2b2b2b", compact)
        self.assertNotRegex(css, r"\.expense[\s,{:]")
        self.assertIn(".drop-mobile", css)
        self.assertIn("@media(max-width:375px)", compact)

    def _usage_totals(self, period: str) -> dict:
        rows = json.loads(USAGE_FIXTURE.read_text(encoding="utf-8"))
        start, end = PERIOD_BOUNDS[period]
        picked = [row for row in rows if start <= str(row["createdAt"])[:10] <= end]
        return {
            "calls": len(picked),
            "input": sum(int(row["inputTokens"]) for row in picked),
            "output": sum(int(row["outputTokens"]) for row in picked),
            "cost": round(sum(float(row["costUsd"]) for row in picked), 4),
        }

    def test_admin_usage_is_404_without_session_or_guild_role(self):
        expected = self._usage_totals("7d")
        for path in (
            "/admin/usage",
            "/admin/usage?role=member",
            "/admin/usage?role=operator",
            "/admin/usage?role=approver",
        ):
            code, body = self.get_status(path)
            self.assertEqual(code, 404, path)
            self.assertNotIn('id="usage-chips"', body)
            self.assertNotIn("입력 토큰", body)
            self.assertNotIn(str(expected["input"]), body)
            self.assertNotIn(f"{expected['cost']:.4f}", body)
            self.assertNotIn("9999", body)

    def test_admin_usage_totals_match_fixture_rows(self):
        for period in ("1d", "7d", "30d"):
            extra = "" if period == "7d" else f"&period={period}"
            page = _visible(self.get(f"/admin/usage?admin=1{extra}"))
            expected = self._usage_totals(period)
            chips = _chunk(page, "usage-chips")
            self.assertTrue(chips, period)
            self.assertIn(str(expected["calls"]), _chunk(chips, "usage-calls"))
            self.assertIn(str(expected["input"]), _chunk(chips, "usage-input"))
            self.assertIn(str(expected["output"]), _chunk(chips, "usage-output"))
            self.assertIn(f"{expected['cost']:.4f}", _chunk(chips, "usage-cost"))
            self.assertNotIn("9999", chips)

    def test_admin_usage_html_has_no_prompt_image_result(self):
        page = _visible(self.get("/admin/usage?admin=1"))
        body = _chunk(page, "admin-usage")
        self.assertTrue(body)
        self.assertNotRegex(body, r"prompt|image|result", re.I)
        self.assertIn('id="usage-chips"', body)
        self.assertIn("usage-card-row", body)

    def test_admin_usage_css_has_mobile_fold(self):
        page = self.get("/admin/usage?admin=1")
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', page)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = css.replace(" ", "").lower()
        self.assertIn("@media", compact)
        self.assertIn("760px", compact)
        self.assertIn("usage-card-row", css)
        self.assertIn("overflow-x:hidden", compact)
