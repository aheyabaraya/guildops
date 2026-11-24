"""Local Next face. Calls the shipped bin/guildops-face server."""

from __future__ import annotations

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

from service.test_local_service import _xlsx_book

ROOT = Path(__file__).resolve().parents[1]
FACE = ROOT / "face"
BIN = ROOT / "bin" / "guildops-face"


def _visible(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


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

    def get(self, path: str) -> str:
        with urllib.request.urlopen(self.base + path, timeout=10) as res:
            self.assertEqual(res.status, 200)
            return res.read().decode()

    def post(self, path: str, form: dict) -> str:
        data = urllib.parse.urlencode(form, doseq=True).encode()
        request = urllib.request.Request(self.base + path, data=data)
        with urllib.request.urlopen(request, timeout=10) as res:
            self.assertEqual(res.status, 200)
            return res.read().decode()

    def post_status(self, path: str, form: dict) -> tuple[int, str]:
        data = urllib.parse.urlencode(form, doseq=True).encode()
        request = urllib.request.Request(self.base + path, data=data)
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            return err.code, body

    def test_entry_lists_roles_without_amounts(self):
        home = _visible(self.get("/"))
        self.assertIn("구성원으로 들어가요", home)
        self.assertIn("총무로 들어가요", home)
        self.assertIn("승인자로 들어가요", home)
        self.assertIn("Discord 로그인은 없어요", home)
        self.assertNotIn('id="recap"', home)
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

    def test_member_home_has_numbers_combat_and_no_tonight(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        self.assertIn("이번 주 2026-11-17부터 2026-11-23까지예요", member)
        self.assertIn('id="app-topbar"', member)
        self.assertIn('id="app-sidebar"', member)
        self.assertIn('id="balance-chart"', member)
        self.assertIn('class="expense"', member)
        self.assertIn('id="recap"', member)
        self.assertIn("내 몫", member)
        combat = re.search(r'id="combat"[^>]*>(.*?)</p>', member, re.S)
        self.assertIsNotNone(combat)
        self.assertEqual(combat.group(1).strip(), "전투력 · 아직 연결 전")
        self.assertNotIn("0", combat.group(1))
        self.assertIn('id="week-raids"', member)
        self.assertIn("게시는 은행 반영이 아니에요", member)
        self.assertIn("이 줄로 물어요", member)
        self.assertIn('id="why"', member)
        self.assertIn('id="chat-form"', member)
        self.assertIn('id="review"', member)
        self.assertNotIn('id="tonight"', member)
        self.assertNotIn('id="connect"', member)
        self.assertNotIn('id="approve-desk"', member)
        self.assertNotIn('id="bank-table"', member)
        self.assertNotIn('name="sale_minor"', member)
        self.assertNotIn('name="participant"', member)
        self.assertNotIn("내판가", member)
        self.assertNotIn("게릴라쟁", member)
        self.assertNotIn("출석✅", member)

    def test_bank_and_raids_are_separate_tabs(self):
        week = self.get("/g/g-zeus?role=member&tab=week")
        bank = self.get("/g/g-zeus?role=member&tab=bank")
        self.assertIn('id="week-raids"', week)
        self.assertNotIn('id="bank-table"', week)
        self.assertIn('id="bank-table"', bank)
        self.assertNotIn('id="week-raids"', bank)
        self.assertNotIn('id="tonight"', bank)
        via_bank = self.get("/g/g-zeus/bank?role=member")
        via_raid = self.get("/g/g-zeus/raid?role=member")
        self.assertIn('id="bank-table"', via_bank)
        self.assertNotIn('id="week-raids"', via_bank)
        self.assertIn('id="week-raids"', via_raid)
        self.assertNotIn('id="bank-table"', via_raid)

    def test_roster_and_contribution_tabs_do_not_use_zero_combat(self):
        roster = self.get("/g/g-zeus?role=member&tab=roster")
        contribution = self.get("/g/g-zeus?role=member&tab=contribution")
        self.assertIn('id="roster-table"', roster)
        self.assertIn("synthetic-alpha", roster)
        self.assertNotIn('id="bank-table"', roster)
        self.assertNotIn('id="week-raids"', roster)
        self.assertIn("아직 연결 전", roster)
        self.assertIn('id="contribution-table"', contribution)
        self.assertNotIn('id="bank-table"', contribution)
        self.assertNotRegex(contribution, r">0<")

    def test_operator_body_is_roster_and_does_not_split(self):
        operator = self.get("/g/g-zeus?role=operator")
        self.assertIn('id="tonight"', operator)
        self.assertIn('id="recap"', operator)
        self.assertIn("참석 명단이 본문", operator)
        self.assertIn("synthetic-bravo", operator)
        self.assertIn('name="sale_minor"', operator)
        self.assertIn("이 시스템에 참석을 적어요", operator)
        self.assertIn("시트를 이 시스템으로 옮겨요", operator)
        self.assertIn("총무는 초안을 만들지 않아요", operator)
        self.assertNotIn("오늘 보탐 초안 만들어요", operator)
        self.assertNotIn('id="week-raids"', operator)
        self.assertNotIn('id="bank-table"', operator)
        body = self.post(
            "/g/g-zeus/tonight",
            {
                "role": "operator",
                "actor": "u-zeus-op",
                "sale_minor": "100",
                "participant": ["c-bravo", "c-charlie"],
            },
        )
        tonight = re.search(r'id="tonight"(.*)id="review"', body, re.S)
        self.assertIsNotNone(tonight)
        self.assertNotIn("50", tonight.group(1))
        self.assertIn("은행에 넣지 않아요", tonight.group(1))

    def test_member_tonight_post_is_refused_without_amounts(self):
        code, body = self.post_status("/g/g-zeus/tonight", {"role": "member", "sale_minor": "100"})
        self.assertEqual(code, 403)
        self.assertIn("이 세션은 이 작업을 할 수 없어요", body)
        self.assertNotIn("내 몫", body)
        self.assertNotIn('id="recap"', body)

    def test_unconnected_operator_sees_connect_not_tonight(self):
        page = self.get("/g/g-zeus?role=operator&sheet=off")
        self.assertIn('id="connect"', page)
        self.assertIn("플레이시트를 연결해요", page)
        self.assertNotIn('id="tonight"', page)
        self.assertIn('id="combat"', page)
        member = self.get("/g/g-zeus?role=member&sheet=off")
        self.assertNotIn('id="connect"', member)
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
        self.assertIn('id="tonight"', page)
        self.assertNotIn(nick, page)
        self.assertNotIn("제우스 낭만연합", page)
        self.assertNotIn(str(path), page)

    def test_live_frame_shows_synthetic_rows_and_keeps_drafts_off_the_member(self):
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
            week = self.get("/g/g-zeus?role=member&frame=1&tab=week")
            bank = self.get("/g/g-zeus?role=member&frame=1&tab=bank")
            checks = self.get("/g/g-zeus?role=member&frame=1&tab=contribution")
            lords = _visible(self.get("/g/g-lords?role=member&frame=1"))
            hit = _visible(self.get("/g/g-hit?role=member&frame=1"))
        self.assertIn("자기 현황", member)
        self.assertIn("중앙 관리", member)
        self.assertIn('id="hud-board"', member)
        self.assertIn("검산은 은행 옆이고 원장이 아니에요", member)
        self.assertIn("원본 시트", member)
        self.assertNotIn(nick, member)
        self.assertNotIn(check, member)
        self.assertNotIn('id="week-raids"', member)
        self.assertNotIn('id="bank-table"', member)
        self.assertNotIn('id="tonight"', member)
        self.assertNotIn("내판가", member)
        self.assertNotIn("제우스 낭만연합", member)
        self.assertIn('id="week-raids"', week)
        self.assertNotIn('id="bank-table"', week)
        self.assertIn('id="bank-table"', bank)
        self.assertIn('id="contribution-table"', bank)
        self.assertIn(nick, bank)
        self.assertIn(check, bank)
        self.assertIn("지원", bank)
        self.assertIn("길드창고", bank)
        self.assertNotIn('id="week-raids"', bank)
        self.assertIn(check, checks)
        self.assertIn(nick, checks)
        self.assertIn("검산은 은행 옆이고 원장이 아니에요", checks)
        self.assertIn('id="bank-table"', checks)
        self.assertIn("시트가 없어도 같은 틀이에요", lords)
        self.assertIn("내판 순번이라는 시트 이름이 없어요.", lords)
        self.assertNotIn("synthetic-alpha", lords)
        self.assertNotIn(nick, lords)
        self.assertIn("전투력 열이 없어요", hit)
        self.assertIn("지원이라는 시트 이름이 없어요", hit)

    def test_approver_has_no_split_form_and_creator_cannot_approve(self):
        approver = self.get("/g/g-zeus?role=approver")
        self.assertIn('id="approve-desk"', approver)
        self.assertIn("승인해요", approver)
        self.assertIn("상태 초안", approver)
        self.assertNotIn('id="tonight"', approver)
        self.assertNotIn('name="sale_minor"', approver)
        self.assertNotIn('name="participant"', approver)
        same = self.post("/g/g-zeus/approve", {"role": "operator", "actor": "u-zeus-op"})
        self.assertIn("초안을 만든 사람은 승인할 수 없습니다.", same)
        self.assertIn("상태는 초안이에요", same)
        held = self.post("/g/g-zeus/approve", {"role": "approver", "actor": "u-zeus-ap"})
        self.assertIn("원장에는 넣지 않아요", held)
        self.assertIn("상태 초안", held)
        code, member = self.post_status("/g/g-zeus/approve", {"role": "member", "actor": "u-zeus-mem"})
        self.assertEqual(code, 403)
        self.assertNotIn('id="recap"', member)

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
        self.assertNotIn('id="recap"', page)
        self.assertNotIn("내 몫", page)

    def test_server_binds_loopback_only(self):
        listing = subprocess.check_output(
            ["lsof", "-nP", f"-iTCP:{self.port}", "-sTCP:LISTEN"],
            text=True,
        )
        self.assertIn(f"127.0.0.1:{self.port}", listing)

    def test_shipped_css_uses_reference_shell(self):
        member = self.get("/g/g-zeus?role=member")
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', member)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        self.assertIn("#2b2b2b", css)
        self.assertIn("#1f8f45", css)
        self.assertIn("#d64545", css)
        self.assertIn(".sidebar", css)
        self.assertIn(".expense", css)
        self.assertNotIn("#f3efe6", css)
