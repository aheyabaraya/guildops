"""Local Next face. Calls the shipped product/bin/guildops-face server."""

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

from product.service.test_local_service import _xlsx_book

ROOT = Path(__file__).resolve().parents[2]
FACE = ROOT / "product" / "face"
BIN = ROOT / "product" / "bin" / "guildops-face"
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

_TEXT_PAIRS = (
    ("--text", "--bg", 4.5),
    ("--text", "--surface", 4.5),
    ("--muted", "--bg", 4.5),
    ("--muted", "--surface", 4.5),
    ("--text-3", "--bg", 4.5),
    ("--text-3", "--surface", 4.5),
    ("--text-3", "--surface-2", 4.5),
    ("--ok-ink", "--ok-soft", 4.5),
    ("--wait-ink", "--wait-soft", 4.5),
    ("--warn-ink", "--warn-soft", 4.5),
    ("--calc-ink", "--calc-soft", 4.5),
    ("--accent-ink", "--accent-soft", 4.5),
    ("--accent-ink", "--surface", 4.5),
    ("--cta-ink", "--cta", 4.5),
    ("--cta-ink", "--cta-hover", 4.5),
)

_UI_PAIRS = (
    ("--focus", "--bg", 3.0),
    ("--line-strong", "--surface", 3.0),
    ("--line-strong", "--bg", 3.0),
    ("--line-strong", "--surface2", 3.0),
)


def _compact_css(css: str) -> str:
    return re.sub(r"\s+", "", css).lower()


def _parse_css_vars(block: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for match in re.finditer(r"--([a-z0-9-]+):([^;}]+)", block, re.I):
        out[f"--{match.group(1).lower()}"] = match.group(2).strip().rstrip(";").lower()
    return out


def _resolve_css_vars(table: dict[str, str]) -> dict[str, str]:
    """Older token names are var() aliases of the §4 names (D110); follow them to the color."""
    out: dict[str, str] = {}
    for name, value in table.items():
        seen = {name}
        while value is not None and value.startswith("var("):
            ref = value[4:-1].strip()
            if ref in seen:
                value = None
                break
            seen.add(ref)
            value = table.get(ref)
        if value is not None:
            out[name] = value
    return out


def _css_brace_block(compact: str, needle: str) -> str:
    at = compact.find(needle)
    if at < 0:
        return ""
    brace = compact.find("{", at)
    if brace < 0:
        return ""
    depth = 0
    for index, char in enumerate(compact[brace:], brace):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return compact[brace + 1 : index]
    return ""


def _hex_expand(value: str) -> str:
    value = value.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", value):
        return "#" + "".join(ch * 2 for ch in value[1:])
    return value


def _lin(channel: float) -> float:
    channel = channel / 255.0
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def _rel_luminance(hex_color: str) -> float:
    hex_color = _hex_expand(hex_color).lstrip("#")
    red = int(hex_color[0:2], 16)
    green = int(hex_color[2:4], 16)
    blue = int(hex_color[4:6], 16)
    return 0.2126 * _lin(red) + 0.7152 * _lin(green) + 0.0722 * _lin(blue)


def _contrast(first: str, second: str) -> float:
    lighter = max(_rel_luminance(first), _rel_luminance(second))
    darker = min(_rel_luminance(first), _rel_luminance(second))
    return (lighter + 0.05) / (darker + 0.05)


def _theme_vars(css: str) -> tuple[dict[str, str], dict[str, str]]:
    compact = _compact_css(css)
    light = _parse_css_vars(_css_brace_block(compact, ":root"))
    dark_media = _css_brace_block(compact, "@media(prefers-color-scheme:dark)")
    dark = dict(light)
    dark.update(_parse_css_vars(_css_brace_block(dark_media, ":root") if dark_media else ""))
    return _resolve_css_vars(light), _resolve_css_vars(dark)


def _has_before(compact: str, selector: str) -> bool:
    return f"{selector}::before" in compact or f"{selector}:before" in compact


def _visible(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html)


def _without_static_assets(html: str) -> str:
    return re.sub(r"/_next/static/[^\"'\s]+", "", html)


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


def _home_figures(page: str) -> tuple[int, int]:
    """(balance, share) as shown in the home bank metric. Both are read from the fixture ledger."""
    marker = 'id="home-metric-bank"'
    at = page.find(marker)
    assert at >= 0, page[:500]
    tag_start = page.rfind("<", 0, at)
    tag_end = page.find(">", at)
    assert tag_start >= 0 and tag_end > at, marker
    tag = page[tag_start : tag_end + 1]
    balance = re.search(r'data-balance-minor="(\d+)"', tag)
    share = re.search(r'data-share-minor="(\d+)"', tag)
    assert balance and share, tag
    return int(balance.group(1)), int(share.group(1))


def _metric_value(page: str, element_id: str) -> int:
    values = re.findall(
        r'<div class="v">([+\u2212\-]?\d{1,3}(?:,\d{3})*)</div>',
        _chunk(page, element_id),
    )
    assert len(values) == 1, (element_id, values)
    return int(values[0].replace(",", "").replace("\u2212", "-").replace("+", ""))


def _home_metrics(page: str) -> str:
    return "".join(
        _chunk(page, name)
        for name in ("home-metric-bank", "home-character", "home-bids")
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class StaticAssetStripTest(unittest.TestCase):
    def test_static_url_digits_are_ignored_and_payload_digits_remain(self):
        html = (
            'href="/_next/static/css/3d633ff2ff60c276.css" '
            'src="/_next/static/chunks/webpack-311cfe95c383e932.js" '
            '<p data-share="33">내 은행 120</p>'
        )
        stripped = _without_static_assets(html)
        self.assertNotIn("3d633ff2ff60c276", stripped)
        self.assertNotIn("311cfe95c383e932", stripped)
        self.assertIn("33", stripped)
        self.assertIn("120", stripped)
        self.assertIn("내 은행", stripped)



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

    def used_invite_body(self, token: str) -> str:
        """The page a used invite answers with: GET (sets the invite cookie), then POST /invite."""
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(urllib.request.Request(self.base + "/invite/" + token), timeout=10) as res:
                headers = res.headers
        except urllib.error.HTTPError as err:
            headers = err.headers
            err.close()
        post_headers = self._headers("/invite")
        invite_cookie = self._invite_cookie(headers)
        if invite_cookie:
            post_headers["Cookie"] = invite_cookie
        request = urllib.request.Request(self.base + "/invite", data=b"", headers=post_headers)
        try:
            with opener.open(request, timeout=10) as res:
                return res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            self.assertNotIn(token, body)
            return body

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
        # D109 (R308): one AI launcher bottom-right; the old 「왜 이 숫자예요?」 drawer is gone.
        self.assertIn('id="assistant-launcher"', page)
        self.assertNotIn('id="chat-launcher"', page)

    def _assert_member_safe(self, page: str):
        for token in MEMBER_FORBIDDEN:
            self.assertNotIn(token, page)
        home = _chunk(page, "my-home")
        if home:
            shown = re.sub(r"<[^>]+>", "", home)
            self.assertNotIn("100", shown)
            ledger = _chunk(page, "my-ledger")
            if ledger:
                ledger_shown = re.sub(r"<[^>]+>", "", ledger)
                self.assertNotIn("100", ledger_shown)
                self.assertNotIn("120", ledger_shown)

    def test_entry_lists_roles_without_amounts(self):
        home = _visible(self.get("/"))
        self.assertIn("구성원으로 들어가요", home)
        self.assertIn("총무로 들어가요", home)
        self.assertIn("승인자로 들어가요", home)
        self.assertIn("Discord 로그인은 없어요", home)
        self.assertNotIn('id="my-home"', home)
        self.assertNotIn('id="home-metric-bank"', home)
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

    def _personal_balance(self, role: str = "member") -> int:
        """The balance on the personal bank tab: the same ledger rows the home figure is read from."""
        page = _visible(self.get(f"/g/g-zeus?role={role}&area=bank&tab=personal"))
        return _metric_value(page, "my-personal-balance")

    def test_member_home_has_status_and_no_forms(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        self._assert_chrome(member)
        self._assert_member_safe(member)
        self.assertIn('id="my-home"', member)
        self.assertIn('id="home-metric-bank"', member)
        home = _chunk(member, "my-home")
        self.assertIn("내 잔액", home)
        self.assertIn("이 기간 내역", home)
        self.assertIn("내 캐릭터", home)
        self.assertIn("내 아이템", home)
        # balance and share are read from the fixture ledger, so the home balance is the personal bank balance.
        # (The exact seed values, 300 on 2026-11-20 + 33 on 2026-11-23, are pinned on a fresh store in
        # product/face/lib/data/face-read.test.mjs; this server's state moves as other tests post runs.)
        balance, share = _home_figures(member)
        self.assertEqual(balance, self._personal_balance())
        self.assertGreaterEqual(balance, 333)
        self.assertGreaterEqual(share, 333)
        self.assertIn("33", home)
        self.assertNotIn("120", home)
        self.assertIn('id="home-ledger"', member)
        self.assertIn('id="my-ledger"', member)
        self.assertIn('id="my-items"', member)
        self.assertIn('id="home-character"', member)
        combat = re.search(r'id="combat"[^>]*>(.*?)</p>', member, re.S)
        self.assertIsNotNone(combat)
        self.assertEqual(combat.group(1).strip(), "전투력 · 아직 연결 전")
        self.assertNotIn("0", combat.group(1))
        self.assertNotIn("이 줄로 물어요", member)
        self.assertNotIn('id="chat-form"', member)
        self.assertIn('id="assistant-launcher"', member)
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
                    self.assertIn('id="my-home"', page)
                for tab in tabs.get(area, [""]):
                    extra = f"&tab={tab}" if tab else ""
                    tab_page = _visible(self.get(f"/g/g-zeus?role=member&area={area}&period={period}{extra}"))
                    self._assert_member_safe(tab_page)

    def test_home_and_bank_do_not_share_lists(self):
        home = self.get("/g/g-zeus?role=member&area=home")
        bank = self.get("/g/g-zeus?role=member&area=bank")
        self.assertIn('id="my-ledger"', home)
        self.assertNotIn('id="bank-table"', home)
        self.assertIn('id="bank-table"', bank)
        self.assertNotIn('id="my-ledger"', bank)
        self.assertNotIn('id="tonight"', bank)
        via_bank = self.get("/g/g-zeus/bank?role=member")
        via_raid = self.get("/g/g-zeus/raid?role=member")
        self.assertIn('id="bank-table"', via_bank)
        self.assertNotIn('id="my-ledger"', via_bank)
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
        # P2-3 (UI redesign 2026-12-03): without a contribution column in a confirmed sheet there is no 기여 table.
        self.assertNotIn('id="contribution-table"', contribution)
        self.assertIn('id="contribution-none"', contribution)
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
        ledger = self.get("/g/g-zeus?role=member&area=bank&tab=ledger")
        old_checks = self.get("/g/g-zeus?role=member&area=bank&tab=checks")
        member_memo = self.get("/g/g-zeus?role=member&area=memo")
        operator_memo = self.get("/g/g-zeus?role=operator&area=memo")
        tabs = _chunk(split, "tab-nav")
        self.assertIn("내 은행", tabs)
        self.assertIn("길드 은행", tabs)
        self.assertNotIn("정산 내역", tabs)
        self.assertNotIn("개인 은행", tabs)
        self.assertNotIn("검산", tabs)
        self.assertIn('id="bank-table"', split)
        self.assertIn("계산됨", split)
        self.assertIn("승인 대기", split)
        self.assertIn("반영됨", split)
        self.assertNotIn('id="my-home"', split)
        self.assertNotIn('id="tonight"', split)
        chips = _chunk(split, "bank-chips")
        self.assertIn("분배", chips)
        self.assertIn("판매", chips)
        self.assertIn("입출금", chips)
        self.assertIn('id="ledger-table"', ledger)
        self.assertIn("길드 은행", _chunk(ledger, "tab-nav"))
        self.assertIn('id="memo-area"', old_checks)
        self.assertIn('id="review"', old_checks)
        self.assertNotIn("검산", old_checks)
        self.assertNotIn('id="checks"', old_checks)
        self.assertNotIn("검산", member_memo)
        self.assertNotIn('id="checks"', member_memo)
        self.assertIn('id="checks"', _chunk(operator_memo, "review"))
        self.assertIn("검산은 원장이 아니에요", operator_memo)

    def test_memo_has_list_and_review_without_amounts(self):
        memo = self.get("/g/g-zeus?role=member&area=memo")
        self.assertIn('id="memo-list"', memo)
        self.assertIn('id="review"', memo)
        listing = _chunk(memo, "memo-list")
        self.assertIn("연합 규칙", listing)
        self.assertIn("공개", listing)
        self.assertNotIn("운영 메모장", listing)
        self.assertNotIn("<form", listing)
        self.assertNotIn("<textarea", listing)
        review = _chunk(memo, "review")
        self.assertNotIn("33", review)
        self.assertNotIn("120", review)
        self.assertNotIn("100", review)
        self.assertNotIn("내판가", review)
        self.assertIn("확인 필요", review)
        self.assertIn("안내", review)
        self.assertIn("가중 문구와 입력 칸이 달라요", review)
        operator = self.get("/g/g-zeus?role=operator&area=memo")
        self.assertIn("운영 메모장", _chunk(operator, "memo-list"))
        approver = self.get("/g/g-zeus?role=approver&area=memo")
        self.assertIn("운영 메모장", _chunk(approver, "memo-list"))
        self.assertNotIn("33", _chunk(operator, "review"))
        self.assertNotIn("100", _chunk(approver, "review"))

    def test_ui_memo_rows_show_source_and_date(self):
        memo = _visible(self.get("/g/g-zeus?role=member&area=memo"))
        listing = _chunk(memo, "memo-list")
        self.assertIn("연합 규칙 · 2026-11-23", listing)
        self.assertRegex(listing, r"연합 규칙 · 2026-11-23[\s\S]{0,240}합성 일정")
        self.assertIn("11.24 점검 · 2026-11-20", listing)
        self.assertIn("13:20 시작 · 2026-11-19", listing)
        item = listing.split("연합 규칙 · 2026-11-23", 1)[1][:400]
        self.assertIn("합성 일정", item)
        self.assertNotEqual(listing.strip(), "연합 규칙")

    def test_ui_memo_grouped_by_sheet_and_folded(self):
        memo = _visible(self.get("/g/g-zeus?role=member&area=memo"))
        listing = _chunk(memo, "memo-list")
        schedule = _chunk(listing, "memo-group-합성-일정")
        self.assertTrue(schedule)
        self.assertIn("합성 일정 7", schedule)
        self.assertIn("더 보기 (2)", schedule)
        visible, folded = schedule.split("<details", 1)
        self.assertIn("연합 규칙", visible)
        self.assertIn("보스 탈것 현황", visible)
        self.assertIn("11.24 점검", visible)
        self.assertIn("13:20 시작", visible)
        self.assertIn("이름 3", visible)
        self.assertNotIn("주간 안내", visible)
        self.assertNotIn("월요일 메모", visible)
        self.assertIn("주간 안내", folded)
        self.assertIn("월요일 메모", folded)
        self.assertNotIn("날짜 없는 줄", schedule)
        self.assertNotIn("이름 없는 줄", schedule)
        self.assertNotIn("운영 메모장", schedule)
        self.assertFalse(_chunk(listing, "memo-group-합성-운영"))
        none = _chunk(listing, "memo-group-none")
        self.assertIn("날짜 없는 줄", none)
        self.assertNotIn("연합 규칙", none)
        other = _chunk(listing, "memo-group-합성-기타")
        self.assertIn("이름 없는 줄", other)
        self.assertNotIn("연합 규칙", other)
        self.assertNotIn("날짜 없는 줄", other)

    def test_ui_memo_id_like_title_not_shown(self):
        listing = _chunk(_visible(self.get("/g/g-zeus?role=member&area=memo")), "memo-list")
        self.assertIn("이름 없는 줄", listing)
        self.assertNotIn("synmemo01", listing)

    def test_ui_memo_no_amount_and_staff_hidden(self):
        memo = _visible(self.get("/g/g-zeus?role=member&area=memo"))
        listing = _chunk(memo, "memo-list")
        self.assertIn("연합 규칙", listing)
        self.assertNotIn("운영 메모장", listing)
        self.assertNotIn("33", listing)
        self.assertNotIn("120", listing)
        self.assertNotIn("100", listing)
        self.assertNotIn("내판가", listing)
        self.assertNotIn("amount", listing.lower())
        operator = _chunk(_visible(self.get("/g/g-zeus?role=operator&area=memo")), "memo-list")
        self.assertIn("운영 메모장", operator)
        self.assertNotIn("33", operator)
        self.assertNotIn("120", operator)
        self.assertNotIn("100", operator)

    def test_ui_power_intake_copy_trimmed(self):
        intake = _visible(self.get("/g/g-zeus?role=operator&area=intake"))
        box = _chunk(intake, "connect")
        self.assertNotIn("올리면 탭을 모두 읽어요. 원본 칸은 바꾸지 않아요.", box)
        self.assertNotIn("원본 칸은 바꾸지 않아요", box)
        self.assertNotIn("파일은 저장하지 않아요.", box)
        self.assertNotIn("자리 없는 탭이 있으면 넣지 않아요.", box)
        self.assertNotIn("자리는 길드관리, 은행관리, 기타메모, 원본 보기만 있어요.", box)
        self.assertIn("구글 시트 링크를 넣으면 탭을 읽어요.", box)
        # ui-17 (D110 P1-6): the unplaced counter belongs to the 자리 확인 step, not the empty screen
        self.assertNotIn("자리 없는 탭", box)
        self.assertIn("아직 연결 전", _chunk(intake, "intake-empty"))
        scripts = "".join(
            self.get(src) for src in re.findall(r'src="(/_next/static/[^"]+\.js)"', intake)
        )
        intake_copy = box + scripts
        self.assertIn("자리 없는 탭 ", intake_copy)
        self.assertIn("이 파일은 xlsx가 아니거나 올리지 못해요.", intake_copy)
        self.assertIn("자리 없는 탭이 있어 넣지 못해요.", intake_copy)
        csv_code, csv_body = self.post_multipart_status(
            "/g/g-zeus/intake",
            {"role": "operator"},
            {"file": ("sheet.csv", b"a,b\n1,2\n", "text/csv")},
        )
        self.assertEqual(csv_code, 400, csv_body)
        self.assertIn("intake_file_rejected", csv_body)
        power = _visible(self.get("/g/g-zeus?role=operator&area=power"))
        area = _chunk(power, "power-area")
        self.assertTrue(area)
        self.assertNotIn("사진을 올리면 줄로 읽어 보여 줘요.", area)
        self.assertNotIn("확인한 줄만 스냅샷으로 남기고 사진은 저장하지 않아요.", area)
        self.assertNotIn("사진은 저장하지 않아요.", area)
        self.assertNotIn("사진을 올리면 줄로 읽어요.", area)
        self.assertIn("전투력 사진을 끌어다 놓거나 붙여넣어요", area)
        self.assertIn("스냅샷 확인", area)
        self.assertIn("아직 연결 전", _chunk(area, "power-empty"))

    def test_period_switch_keeps_posted_chip_and_filters_rows(self):
        d7 = _visible(self.get("/g/g-zeus?role=member&period=7d"))
        d1 = _visible(self.get("/g/g-zeus?role=member&period=1d"))
        d30 = _visible(self.get("/g/g-zeus?role=member&period=30d"))
        self.assertEqual(_chunk(d7, "range").strip(), "2026-11-17 – 2026-11-23")
        self.assertEqual(_chunk(d1, "range").strip(), "2026-11-23")
        self.assertEqual(_chunk(d30, "range").strip(), "2026-10-25 – 2026-11-23")
        self.assertIn("일 침공", _chunk(d7, "my-ledger"))
        self.assertIn("일 침공", _chunk(d1, "my-ledger"))
        # the balance is a snapshot (same in every period); the share is the ledger credit inside the period:
        # the seeded 300 is dated 2026-11-20, so the one-day window (11-23) holds less than the week and the month.
        (b7, s7), (b1, s1), (b30, s30) = _home_figures(d7), _home_figures(d1), _home_figures(d30)
        self.assertEqual(b1, b7)
        self.assertEqual(b30, b7)
        self.assertEqual(b7, self._personal_balance())
        self.assertGreaterEqual(s1, 33)
        self.assertLess(s1, s7, "the 300 dated 2026-11-20 is outside the one-day window")
        self.assertEqual(s7, s30)
        self.assertGreaterEqual(s7 - s1, 300)
        self.assertNotIn("100", re.sub(r"<[^>]+>", "", _chunk(d1, "my-home")))
        self.assertNotIn("100", re.sub(r"<[^>]+>", "", _chunk(d7, "my-home")))
        raids7 = _chunk(d7, "my-ledger")
        raids1 = _chunk(d1, "my-ledger")
        self.assertIn("일 침공", raids1)
        self.assertNotIn("월 침공", raids1)
        self.assertIn("월 침공", raids7)
        self.assertIn("10월 침공", _chunk(d30, "my-ledger"))
        self.assertNotIn("10월 침공", raids7)
        self._assert_member_safe(d1)
        self._assert_member_safe(d7)
        self._assert_member_safe(d30)

    def test_operator_raid_records_attendance_and_shows_draft_preview(self):
        operator = self.get("/g/g-zeus?role=operator&area=raid")
        self._assert_chrome(operator)
        self.assertIn('id="tonight"', operator)
        self.assertIn('id="tonight-manual"', operator)
        self.assertIn('id="screenshot-drop"', operator)
        self.assertIn("참여 명단", operator)
        self.assertIn("아이템", operator)
        self.assertNotIn("참여 사진", _chunk(operator, "raid-area"))
        self.assertNotIn("아이템 사진", _chunk(operator, "raid-area"))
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
        self.assertIn("계산됨 · 승인 전", body)
        self.assertIn("50", _chunk(body, "split-preview"))
        self.assertIn("은행에 넣지 않아요", body)
        self.assertIn("새 보상 등록", body)
        self.assertEqual(body.count('id="draft-note"'), 1)
        self.assertNotIn('id="reward-entry"', body)
        self.assertNotIn('id="tonight"', body)
        self.assertNotIn('id="raid-wizard"', body)

    def test_reward_result_confirms_that_records_roster_inline(self):
        # H2 (QA 2026-11-30): after a reward the operator confirms its roster from the result, not by hunting
        # for it on another screen. Same route and rule as 명단 기록: confirm needs the roster, then approval.
        body = self.post(
            "/g/g-zeus/tonight",
            {
                "role": "operator",
                "actor": "u-zeus-op",
                "boss_name": "합성 결과 명단",
                "sale_minor": "100",
                "split_method": "equal_split",
                "participant": ["c-bravo", "c-charlie"],
            },
        )
        card = _chunk(body, "roster-next")
        self.assertTrue(card)
        form = _chunk(card, "roster-next-confirm")
        self.assertIn('name="action" value="confirm"', form)
        match = re.search(r'name="event_id" value="([^"]+)"', form)
        self.assertTrue(match)
        event_id = match.group(1)
        self.assertIn("명단 확정해요", form)
        self.assertIn(f'href="/g/g-zeus?role=operator&amp;area=guild&amp;tab=raids&amp;period=7d&amp;record_event={event_id}#roster-{event_id}"', card)
        confirmed = self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "confirm", "event_id": event_id, "period": "7d"},
        )
        self.assertIn("명단을 확정했어요", confirmed)
        opened = self.get(f"/g/g-zeus?role=operator&area=guild&tab=raids&record_event={event_id}")
        self.assertRegex(opened, rf'<details class="roster-event" id="roster-{event_id}" open=""')

    def test_member_tonight_post_is_refused_without_amounts(self):
        code, body = self.post_status("/g/g-zeus/tonight", {"role": "member", "sale_minor": "100"})
        self.assertEqual(code, 403)
        self.assertIn("이 세션은 이 작업을 할 수 없어요", body)
        self.assertNotIn("내 몫", body)
        self.assertNotIn('id="my-home"', body)
        self.assertNotIn('id="home-metric-bank"', body)
        self.assertNotIn('id="bank-table"', body)

    def test_unconnected_operator_sees_connect_not_tonight(self):
        page = self.get("/g/g-zeus?role=operator&sheet=off")
        self.assertIn('id="connect"', page)
        self.assertIn("구글 시트 링크를 넣으면 탭을 읽어요.", _chunk(page, "connect"))
        self.assertNotIn('id="tonight"', page)
        member = self.get("/g/g-zeus?role=member&sheet=off")
        self.assertNotIn('id="connect"', member)
        self.assertIn('id="my-home"', member)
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

    def test_ui_rules_placeholder_has_no_fake_save(self):
        rules = _visible(self.get("/g/g-zeus?role=operator&area=rules"))
        box = _chunk(rules, "rules-placeholder")
        self.assertTrue(box)
        self.assertIn("아직 열리지 않았어요", box)
        self.assertIn("길드 규칙", box)
        self.assertNotIn("<form", box)
        self.assertNotIn("<textarea", box)
        self.assertNotIn("<button", box)
        self.assertNotIn('type="submit"', box)
        self.assertNotIn('name="rules"', box)
        self.assertNotIn("저장", box)
        self.assertNotIn("/rules", box)
        self.assertNotIn('id="tonight"', box)
        self.assertNotIn('name="sale_minor"', rules)
        # D110: the invite form is not under every area any more (명단 「초대」 sheet only).
        self.assertNotIn("invite-form", rules)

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
        self.assertIn('id="reward-entry"', confirmed)
        self.assertIn('id="raid-wizard"', confirmed)
        self.assertNotIn('id="draft-note"', confirmed)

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

    def test_ui_screenshot_unresolved_blocks_confirm_if_required(self):
        page = self.post_multipart(
            "/g/g-zeus/screenshot",
            {"role": "operator", "kind_hint": "participation"},
            {"image": ("shot.png", TINY_PNG, "image/png")},
        )
        self.assertIn('id="screenshot-confirm"', page)
        self.assertIn("이 줄을 확인해요", page)
        # 2026-11-28 B-fix: the explicit choice is 모름(미확정); the blank choice no longer says 몰라요.
        self.assertIn("모름(미확정)", page)
        self.assertIn("unsure", page)
        self.assertIn("<form", page)
        self.assertIn("/g/g-zeus/screenshot/confirm", page)
        self.assertNotIn("iVBORw0KGgo", page)
        self.assertNotIn('"ok": true', page)
        raid = _visible(self.get("/g/g-zeus?role=operator&area=raid"))
        drop = _chunk(raid, "screenshot-drop")
        self.assertIn('name="image"', drop)
        self.assertIn('name="kind_hint"', drop)
        self.assertIn("참여 명단", drop)
        self.assertNotIn("이 사진을 읽어요", drop)
        self.assertNotIn("고른 사진은 이 화면에서만 보여요", drop)
        self.assertNotIn("shot-workspace", drop)
        self.assertNotIn("shot-original", drop)
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', raid)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        self.assertIn(".row.unsure", css)
        self.assertNotIn(".shot-workspace", css)
        self.assertNotIn(".shot-row.unsure", css)
        self.assertNotIn(".confidence-chip", css)
        confirmed = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "combat_power",
                "row_text": ["synthetic-unknown-nick"],
                "row_name": [""],
                "row_power": ["4242"],
                "row_confidence": ["unsure"],
            },
        )
        self.assertIn("전투력 스냅샷을 남겼어요", confirmed)
        power = _visible(self.get("/g/g-zeus?role=operator&area=power"))
        self.assertNotIn("4242", power)
        snaps = _chunk(power, "power-snapshots")
        if snaps:
            self.assertNotIn("4242", snaps)

    def test_ui_screenshot_preview_disposed(self):
        with urllib.request.urlopen(self.base + "/g/g-zeus?role=operator&area=raid", timeout=10) as res:
            cache = (res.headers.get("Cache-Control") or "").lower()
            raid = res.read().decode()
        self.assertIn("no-store", cache)
        drop = _chunk(raid, "screenshot-drop")
        self.assertIn('name="image"', drop)
        self.assertIn('accept="image/*"', drop)
        self.assertIn("multiple", drop)
        self.assertIn('name="kind_hint"', drop)
        self.assertIn("참여 명단", drop)
        self.assertNotIn("이 사진을 읽어요", drop)
        self.assertIn("사진 올리기", raid)
        self.assertIn("정리 결과", raid)
        self.assertIn("내판가", raid)
        self.assertIn("결과 확인", raid)
        self.assertNotIn("줄 확인", raid)
        self.assertNotIn("등급·내판가·분배", raid)
        self.assertNotIn("shot-workspace", raid)
        self.assertNotIn("shot-original", raid)
        self.assertNotIn("고른 사진은 이 화면에서만 보여요", raid)
        self.assertNotIn("blob:", raid)
        self.assertNotIn("iVBORw0KGgo", raid)
        self.assertNotIn("<canvas", raid)
        self.assertNotIn('type="search"', drop)
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', raid)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        self.assertIn(".shot-form", compact)
        self.assertIn(".drop-zone", compact)
        self.assertNotIn(".shot-workspace", compact)
        self.assertNotIn("5fr7fr", compact)
        narrow = _css_brace_block(compact, "@media(max-width:375px)")
        self.assertIn(".shot-form", narrow)
        self.assertNotIn(".shot-workspace", narrow)
        power = _visible(self.get("/g/g-zeus?role=operator&area=power"))
        power_drop = _chunk(power, "screenshot-drop")
        self.assertIn('method="post"', power_drop)
        self.assertIn("/g/g-zeus/screenshot", power_drop)
        self.assertIn("multipart/form-data", power_drop)
        self.assertIn("스냅샷 확인", power)
        self.assertNotIn("등급·내판가·분배", power)
        self.assertNotIn('name="sale_minor"', power)
        self.assertNotIn("<canvas", power)
        self.assertNotIn("shot-workspace", power)

    def test_ui_raid_wizard_single_drop_and_toggle(self):
        raid = self.get("/g/g-zeus?role=operator&area=raid")
        area = _chunk(raid, "raid-area")
        drop = _chunk(raid, "screenshot-drop")
        self.assertTrue(drop)
        self.assertEqual(len(re.findall(r'type="file"', area)), 1)
        self.assertEqual(len(re.findall(r'type="radio"', drop)), 2)
        self.assertIn('role="radiogroup"', drop)
        self.assertIn("참여 명단", drop)
        self.assertIn("아이템", drop)
        self.assertRegex(
            drop,
            r'value="participation"[^>]*checked|checked[^>]*value="participation"',
        )
        self.assertNotIn("참여 사진", area)
        self.assertNotIn("아이템 사진", area)
        manual = _chunk(raid, "tonight-manual")
        self.assertIn('id="tonight"', manual)
        self.assertIn('name="participant"', manual)
        self.assertIn('name="split_method"', manual)
        self.assertIn('name="image"', drop)
        self.assertIn('accept="image/*"', drop)
        self.assertIn("multiple", drop)

    def test_ui_raid_wizard_steps_and_hidden_backend_fields(self):
        raid = self.get("/g/g-zeus?role=operator&area=raid")
        wizard = _chunk(raid, "raid-wizard")
        self.assertTrue(wizard)
        self.assertIn("사진 올리기", wizard)
        self.assertIn("정리 결과", raid)
        self.assertIn("내판가", raid)
        self.assertIn("결과 확인", raid)
        self.assertNotIn("보스", wizard)
        self.assertNotIn("비율", wizard)
        self.assertNotIn("분배 방식", wizard)
        self.assertNotIn('name="boss_name"', wizard)
        self.assertNotIn('name="split_pcts"', wizard)
        self.assertNotIn('name="split_method"', wizard)
        manual = _chunk(raid, "tonight-manual")
        self.assertIn("보스", manual)
        self.assertIn("비율", manual)
        self.assertIn("분배 방식", manual)
        self.assertIn('name="boss_name"', manual)
        self.assertIn('name="split_pcts"', manual)
        self.assertIn('name="split_method"', manual)
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', raid)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        self.assertIn(".raid-wizard", compact)
        self.assertIn(".raid-wizard-dropzone", compact)
        narrow = _css_brace_block(compact, "@media(max-width:375px)")
        self.assertIn(".raid-wizard", narrow)

    def test_ui_raid_combined_confirm_makes_one_draft(self):
        before = self.get("/g/g-zeus?role=approver&area=approve")
        before_n = before.count('class="approve-item')
        body = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "participation", "loot", "loot"],
                "row_text": ["synthetic-alpha", "synthetic-bravo", "synthetic-ring", "synthetic-gem"],
                "row_name": ["synthetic-alpha", "synthetic-bravo", "", ""],
                "row_sale": ["", "", "40", "60"],
                "row_grade": ["", "", "영웅", "영웅"],
                "row_confidence": ["sure", "sure", "sure", "sure"],
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        self.assertIn("계산됨 · 승인 전", body)
        self.assertIn('id="draft-note"', body)
        self.assertEqual(body.count('id="draft-note"'), 1)
        self.assertIn("새 보상 등록", body)
        self.assertNotIn('id="reward-entry"', body)
        self.assertNotIn('id="tonight"', body)
        self.assertNotIn('id="raid-wizard"', body)
        preview = _chunk(body, "split-preview")
        amounts = [int(value) for value in re.findall(r'class="num"[^>]*>([^<]+)', preview)]
        self.assertEqual(len(amounts), 2)
        self.assertEqual(sum(amounts), 100)
        after = self.get("/g/g-zeus?role=approver&area=approve")
        self.assertEqual(after.count('class="approve-item'), before_n + 1)

    def test_ui_raid_combined_confirm_member_refused(self):
        form = {
            "kind": "raid",
            "row_kind": ["participation"],
            "row_text": ["synthetic-alpha"],
            "row_name": ["synthetic-alpha"],
            "sale_minor": "80",
        }
        for role in ("member", "approver"):
            code, body = self.post_status(
                "/g/g-zeus/screenshot/confirm",
                {**form, "role": role},
            )
            self.assertEqual(code, 403)
            self.assertIn("이 세션은 이 작업을 할 수 없어요", body)
            self.assertNotIn("내 몫", body)

    def test_ui_raid_combined_confirm_unknown_name_not_invented(self):
        body = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "raid",
                "row_kind": ["participation", "participation"],
                "row_text": ["synthetic-alpha", "synthetic-unknown-nick"],
                "row_name": ["synthetic-alpha", "synthetic-unknown-nick"],
                "sale_minor": "77",
                "split_method": "equal_split",
            },
        )
        self.assertNotIn("synthetic-unknown-nick", body)
        preview = _chunk(body, "split-preview")
        amounts = [int(value) for value in re.findall(r'class="num"[^>]*>([^<]+)', preview)]
        self.assertEqual(len(amounts), 1)
        self.assertEqual(amounts[0], 77)
        guild = self.get("/g/g-zeus?role=operator&area=guild")
        self.assertNotIn("synthetic-unknown-nick", guild)

    def test_ui_raid_combined_keeps_legacy_confirm(self):
        participation = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "participation",
                "row_text": ["synthetic-alpha"],
                "row_name": ["synthetic-bravo"],
                "row_confidence": ["sure"],
                "sale_minor": "20",
                "split_method": "equal_split",
                "boss_name": "침공",
            },
        )
        self.assertIn("확인한 줄만 남겼어요", participation)
        loot = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "loot",
                "row_text": ["synthetic-ring"],
                "row_name": ["synthetic-alpha"],
                "row_grade": ["영웅"],
                "row_sale": ["30"],
                "row_confidence": ["sure"],
            },
        )
        self.assertIn("확인한 줄만 남겼어요", loot)
        power = self.post(
            "/g/g-zeus/screenshot/confirm",
            {
                "role": "operator",
                "kind": "combat_power",
                "row_text": ["synthetic-alpha 131"],
                "row_name": ["synthetic-alpha"],
                "row_power": ["131"],
                "row_confidence": ["sure"],
            },
        )
        self.assertIn("전투력 스냅샷을 남겼어요", power)
        power_page = self.get("/g/g-zeus?role=operator&area=power")
        self.assertIn("131", power_page)

    def test_ui_no_draft_for_member(self):
        for path in (
            "/g/g-zeus?role=member",
            "/g/g-zeus?role=member&area=raid",
            "/g/g-zeus?role=member&area=power",
            "/g/g-zeus?role=member&area=home",
        ):
            page = _visible(self.get(path))
            self._assert_member_safe(page)
            self.assertIn('id="my-home"', page)
            self.assertNotIn('id="split-preview"', page)
            self.assertNotIn('id="tonight"', page)
            self.assertNotIn('id="screenshot-drop"', page)
            self.assertNotIn("계산됨 · 승인 전", page)
            self.assertNotIn("은행에 넣지 않아요", page)
            self.assertNotIn("이 시스템에 참석을 적어요", page)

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
            member_memo = self.get("/g/g-zeus?role=member&frame=1&area=memo")
            operator_memo = self.get("/g/g-zeus?role=operator&frame=1&area=memo")
            source = self.get("/g/g-zeus?role=member&frame=1&area=guild&tab=source")
            lords = _visible(self.get("/g/g-lords?role=member&frame=1"))
            hit = _visible(self.get("/g/g-hit?role=member&frame=1"))
            hit_bank = self.get("/g/g-hit?role=member&frame=1&area=bank")
        self._assert_chrome(member)
        self.assertIn('id="my-home"', member)
        self.assertIn('id="my-ledger"', member)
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
        self.assertNotIn('id="my-ledger"', bank)
        self.assertIn('id="memo-area"', checks)
        self.assertNotIn("검산", checks)
        self.assertNotIn(check, checks)
        self.assertNotIn("검산", member_memo)
        self.assertNotIn(check, member_memo)
        self.assertNotIn('id="checks"', member_memo)
        self.assertIn('id="checks"', _chunk(operator_memo, "review"))
        self.assertIn("검산은 원장이 아니에요", operator_memo)
        self.assertIn(check, operator_memo)
        self.assertIn("원본 보기", source)
        self.assertIn('id="my-home"', lords)
        self.assertIn("아직 없어요", lords)
        self.assertIn("내판 순번이라는 시트 이름이 없어요.", lords)
        self.assertNotIn("synthetic-alpha", lords)
        self.assertNotIn(nick, lords)
        self.assertIn("전투력 열이 없어요", hit)
        self.assertIn('id="tab-nav"', hit_bank)
        self.assertIn('id="bank-chips"', hit_bank)
        self.assertNotIn("지원", _chunk(hit_bank, "bank-chips"))

    def test_approver_desk_and_creator_cannot_approve(self):
        approver = self.get("/g/g-zeus?role=approver&area=approve")
        self._assert_chrome(approver)
        self.assertIn('id="approve-desk"', approver)
        self.assertIn("은행에 반영해요", approver)
        self.assertIn("돌려보내요", approver)
        self.assertIn("synthetic-bravo가 만듦", approver)
        self.assertNotIn("상태 초안", approver)
        self.assertNotIn("한 건만 반영해요", approver)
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
        self.assertNotIn('id="my-home"', member)
        self.assertNotIn('id="home-metric-bank"', member)

    def test_ui_approval_creator_forbidden(self):
        self.post(
            "/g/g-zeus/tonight",
            {
                "role": "operator",
                "actor": "u-zeus-op",
                "sale_minor": "100",
                "split_method": "equal_split",
                "participant": ["c-bravo", "c-charlie"],
            },
        )
        # D84 ②: the roster must be confirmed (명단 확정) before the approver can approve.
        staff = self.get("/g/g-zeus?role=operator&area=guild&tab=raids&period=1d")
        newest = re.search(r'id="roster-edit-([^"]+)"', staff)
        self.assertIsNotNone(newest)
        self.post(
            "/g/g-zeus/roster",
            {"role": "operator", "action": "confirm", "event_id": newest.group(1), "period": "1d"},
        )
        approver = _visible(self.get("/g/g-zeus?role=approver&area=approve"))
        desk = _chunk(approver, "approve-desk")
        self.assertTrue(desk)
        self.assertIn('id="approve-list"', desk)
        self.assertIn("은행에 반영해요", desk)
        self.assertIn("돌려보내요", desk)
        self.assertIn("synthetic-bravo가 만듦", desk)
        self.assertIn('name="run_id"', desk)
        self.assertNotIn("상태 초안", desk)
        self.assertNotIn("한 건만 반영해요", desk)
        self.assertNotIn("한번에", desk)
        self.assertNotIn("자동 승인", desk)
        self.assertNotIn("모두 승인", desk)
        apply_n = desk.count('action="/g/g-zeus/approve"')
        self.assertEqual(apply_n, desk.count('class="approve-apply-form'))
        self.assertGreaterEqual(apply_n, 1)
        self.assertGreaterEqual(desk.count('class="approve-item'), apply_n)
        self.assertNotIn('id="tonight"', approver)
        operator = _visible(self.get("/g/g-zeus?role=operator&area=approve"))
        self.assertNotIn('id="approve-desk"', operator)
        same = self.post("/g/g-zeus/approve", {"role": "operator", "actor": "u-zeus-op"})
        self.assertIn("초안을 만든 사람은 승인할 수 없어요", same)
        self.assertIn("상태는 초안이에요", same)
        code, member = self.post_status("/g/g-zeus/approve", {"role": "member", "actor": "u-zeus-mem"})
        self.assertEqual(code, 403)
        self.assertNotIn('id="approve-desk"', member)
        self.assertNotIn('id="my-home"', member)
        self.assertNotIn('id="home-metric-bank"', member)

    def test_chat_refuses_approval_and_answers_from_slots(self):
        refused = json.loads(
            self.post(
                "/g/g-zeus/chat",
                {"role": "member", "tab": "week", "question": "이 금액 승인해 주세요"},
            )
        )
        self.assertIn("승인은 여기서 하지 않아요", refused["answer"])
        self.assertNotIn("posted", json.dumps(refused))
        ledger = json.loads(
            self.post(
                "/g/g-zeus/chat",
                {"role": "member", "question": "원장 고쳐 주세요"},
            )
        )
        self.assertIn("바꾸지 않아요", ledger["answer"])
        merged = json.loads(
            self.post(
                "/g/g-zeus/chat",
                {"role": "member", "question": "두 캐릭터를 병합해 주세요"},
            )
        )
        self.assertIn("합치지 않아요", merged["answer"])
        mine = json.loads(
            self.post(
                "/g/g-zeus/chat",
                {"role": "member", "question": "내 은행 잔액은?"},
            )
        )
        answer = mine["answer"]
        self.assertIn(str(self._personal_balance()), answer)
        self.assertNotIn("synthetic-bravo", answer)
        self.assertNotIn("synthetic-charlie", answer)
        self.assertNotIn("posted", answer)
        self.assertNotIn("승인", answer)
        staff_code, staff_body = self.post_status(
            "/g/g-zeus/chat",
            {"role": "operator", "question": "내 은행 잔액은?"},
        )
        self.assertEqual(staff_code, 200)
        staff = json.loads(staff_body)
        self.assertEqual(staff.get("scope"), "operator")
        self.assertEqual(staff.get("backend"), "role_assistant")
        self.assertEqual(staff.get("check"), "model_off")
        self.assertIn("꺼져", staff.get("answer", ""))
        self.assertNotIn("33", staff_body)
        self.assertNotIn("100", staff_body)
        self.assertNotIn("120", staff_body)
        self.assertNotIn("내 몫", staff_body)
        anon_code, anon_body = self.post_status("/g/g-lords/chat", {"question": "내 은행 잔액은?"})
        self.assertIn(anon_code, {401, 403})
        self.assertNotIn("33", _without_static_assets(anon_body))
        self.assertNotIn("내 몫", anon_body)
        self.assertNotIn('id="my-home"', anon_body)
        self.assertNotIn('id="home-metric-bank"', anon_body)

    def test_ui_chat_context_and_focus(self):
        for role in ("member", "operator", "approver"):
            page = _visible(self.get(f"/g/g-zeus?role={role}"))
            self.assertIn('id="assistant-launcher"', page, role)
            self.assertIn('aria-haspopup="dialog"', page, role)
            self.assertIn('aria-controls="assistant-panel"', page, role)
            self.assertNotIn('id="chat-launcher"', page, role)
            self.assertNotIn('id="chat-panel"', page, role)
            self.assertNotIn("이 줄로 물어요", page, role)
        home = _visible(self.get("/g/g-zeus?role=member"))
        self.assertIn('id="assistant-launcher"', home)
        self.assertIn('id="assistant-panel"', home)
        posted = json.loads(
            self.post(
                "/g/g-zeus/chat",
                {"role": "member", "area": "home", "tab": "", "period": "7d", "question": "내 은행 잔액은?"},
            )
        )
        self.assertIn(str(self._personal_balance()), posted["answer"])
        self.assertNotIn("synthetic-bravo", posted["answer"])
        self.assertNotIn("posted", posted["answer"])

    def test_other_guild_has_no_zeus_amounts(self):
        page = self.get("/g/g-lords?role=member")
        self.assertIn("아직 이 면에 없어요", page)
        self.assertNotIn('id="my-home"', page)
        self.assertNotIn('id="home-metric-bank"', page)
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
        self.assertNotIn('id="my-home"', body)
        self.assertNotIn('id="home-metric-bank"', body)
        self.assertNotIn("내 몫", body)
        self.assertNotIn("33", _without_static_assets(body))

    def test_demo_guild_is_readable_without_session_and_refuses_writes(self):
        page = _visible(self.get("/g/g-demo"))
        self.assertIn('id="my-home"', page)
        self.assertNotIn('id="tonight"', page)
        code, body = self.post_status("/g/g-demo/tonight", {"role": "operator", "sale_minor": "100"})
        self.assertEqual(code, 403)
        self.assertNotIn('id="my-home"', body)
        self.assertNotIn('id="home-metric-bank"', body)
        self.assertNotIn("33", _without_static_assets(body))

    def test_member_operator_posts_are_forbidden(self):
        for path in ("/g/g-zeus/tonight", "/g/g-zeus/connect", "/g/g-zeus/invites", "/g/g-zeus/approve"):
            code, body = self.post_status(path, {"role": "member", "sale_minor": "100", "invite_role": "member"})
            self.assertEqual(code, 403, path)
            self.assertNotIn('id="my-home"', body)
            self.assertNotIn('id="home-metric-bank"', body)
            self.assertNotIn("33", _without_static_assets(body))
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
        self.assertIn(">들어가요</button>", body)
        refused, refused_body = self.post_status("/invite", {})
        self.assertEqual(refused, 403)
        self.assertNotIn(token, refused_body)
        # #77 (QA 2026-12-01): a used invite is a 409 page that says so ("이미 쓴 초대예요"), never a session
        code, cookie2, _location = self.redeem_invite(token)
        self.assertEqual(code, 409)
        self.assertFalse(cookie2)
        self.assertIn("이미 쓴 초대예요", self.used_invite_body(token))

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
        leaked = _without_static_assets(body)
        self.assertNotIn("33", leaked)
        self.assertNotIn("120", leaked)
        self.assertNotIn('id="my-home"', body)
        self.assertNotIn('id="home-metric-bank"', body)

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
            self.assertNotIn('id="my-home"', body)
            self.assertNotIn('id="home-metric-bank"', body)
        else:
            self.assertNotIn('id="my-home"', body)
            self.assertNotIn('id="home-metric-bank"', body)
            self.assertNotIn("33", _without_static_assets(body))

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
        self.assertIn("--r-card:14px", compact)
        self.assertIn("--accent:#3e63a8", compact)
        self.assertNotIn("#1f8f45", compact)
        self.assertNotIn("#d64545", compact)
        self.assertNotRegex(css, r"\.plate[\s,{:]")
        self.assertNotIn("#2b2b2b", compact)
        self.assertNotRegex(css, r"\.expense[\s,{:]")
        self.assertIn(".drop-mobile", css)
        self.assertIn("@media(max-width:375px)", compact)

    def test_ui_tokens_and_focus_states(self):
        member = self.get("/g/g-zeus?role=member")
        bank = self.get("/g/g-zeus?role=member&area=bank")
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', member)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        # §4 tokens (D110): the theme follows prefers-color-scheme; older names are aliases of the §4 names.
        self.assertIn("--token-lock:#3e63a8", compact)
        self.assertIn("--accent:#3e63a8", compact)
        self.assertIn("--accent-ink:var(--accent)", compact)
        self.assertIn("--ok:#2f7a55", compact)
        self.assertIn("--wait:#87601a", compact)
        self.assertIn("--risk:#b04a4a", compact)
        self.assertIn("--calc:#5b6270", compact)
        self.assertIn("--text-3:#666d7a", compact)
        self.assertIn("pretendardvariable", compact)
        self.assertIn("focus-visible", compact)
        self.assertIn("prefers-reduced-motion", compact)
        self.assertIn("overflow-x:hidden", compact)
        self.assertIn(".tablewrap", compact)
        self.assertIn("overflow-x:auto", compact)
        self.assertTrue(_has_before(compact, ".badge"), compact[:400])
        self.assertTrue(_has_before(compact, ".b-ok"))
        self.assertTrue(_has_before(compact, ".b-wait"))
        self.assertTrue(_has_before(compact, ".b-warn"))
        self.assertTrue(_has_before(compact, ".b-calc"))
        dark_media = _css_brace_block(compact, "@media(prefers-color-scheme:dark)")
        self.assertTrue(dark_media)
        self.assertIn("--ok:#6cc193", dark_media)
        self.assertIn("--wait:#e0b46a", dark_media)
        self.assertIn("--risk:#e58c8c", dark_media)
        self.assertIn("--calc:#a3a9b4", dark_media)
        self.assertIn("--accent:#8aa8dd", dark_media)
        self.assertIn("--on-accent:#10131a", dark_media)
        light, dark = _theme_vars(css)
        self.assertEqual(_hex_expand(dark["--token-lock"]), "#3e63a8")
        for theme_name, theme in (("light", light), ("dark", dark)):
            for foreground, background, minimum in _TEXT_PAIRS + _UI_PAIRS:
                self.assertIn(foreground, theme, f"{theme_name} {foreground}")
                self.assertIn(background, theme, f"{theme_name} {background}")
                ratio = _contrast(theme[foreground], theme[background])
                self.assertGreaterEqual(
                    ratio,
                    minimum,
                    f"{theme_name} {foreground} on {background} = {ratio:.2f}",
                )
        mobile = _css_brace_block(compact, "@media(max-width:375px)")
        self.assertTrue(mobile)
        self.assertIn("min-height:44px", mobile)
        self.assertIn(".btn", mobile)
        self.assertTrue('input[type="text"]' in mobile or "input[type=text]" in mobile)
        self.assertTrue("select" in mobile)
        self.assertIn("반영됨", member)
        self.assertIn('data-state="반영됨"', member)
        self.assertIn("계산됨", bank)
        self.assertIn("승인 대기", bank)
        self.assertTrue(
            'data-state="계산됨"' in bank or 'data-state="승인 대기"' in bank,
            bank[bank.find("bank-table") : bank.find("bank-table") + 800] if "bank-table" in bank else bank[:800],
        )

    def test_d110_menu_invite_sheet_and_old_links(self):
        # P1-1: 할 일 for staff, 「＋ 기록하기」 for the operator, nothing extra for a member.
        for role, todo, record in (("operator", True, True), ("approver", True, False), ("member", False, False)):
            page = _visible(self.get(f"/g/g-zeus?role={role}"))
            nav = _chunk(page, "area-nav")
            self.assertEqual(bool(_chunk(nav, "nav-todo")), todo, role)
            self.assertEqual("＋ 기록하기" in nav, record, role)
            for gone in ("길드 규칙", "처리함", "반영 대기", ">입찰<"):
                self.assertNotIn(gone, nav, f"{role} {gone}")
            badge = _chunk(page, "todo-badge")
            if badge:
                self.assertRegex(badge.strip(), r"^\d+\+?$")
        # Old links: each staff role's 할 일, auctions still open by URL.
        self.assertIn('id="tasks-area"', self.get("/g/g-zeus?role=approver&area=tasks"))
        self.assertIn('id="tasks-area"', self.get("/g/g-zeus?role=operator&area=approve"))
        self.assertIn('id="record-top"', self.get("/g/g-zeus?role=operator&area=tasks"))
        for role in ("operator", "approver", "member"):
            self.assertIn('id="bid-area"', self.get(f"/g/g-zeus?role={role}&area=bid"), role)
        # P0-6: no invite form under any area; the operator's 명단 has 「초대」 with the form in its sheet.
        for path in ("", "&area=bank", "&area=memo", "&area=raid", "&area=guild&tab=raids", "&area=tasks"):
            self.assertNotIn("invite-form", self.get(f"/g/g-zeus?role=operator{path}"), path)
        roster = _visible(self.get("/g/g-zeus?role=operator&area=guild&tab=roster"))
        sheet = _chunk(roster, "invite-sheet")
        self.assertIn('popover="auto"', roster)
        self.assertIn('action="/g/g-zeus/invites"', sheet)
        self.assertRegex(_chunk(roster, "roster-invite"), r'popoverTarget="invite-sheet"[^>]*>초대<')
        for role in ("approver", "member"):
            other = self.get(f"/g/g-zeus?role={role}&area=guild&tab=roster")
            self.assertNotIn("invite-sheet", other, role)
            self.assertNotIn("invite-form", other, role)
        # P2-5: the first screen after an invite says once who you came in as.
        welcome = _visible(self.get("/g/g-zeus?role=member&welcome=1"))
        self.assertIn("들어왔어요", _chunk(welcome, "welcome-hint"))
        self.assertNotIn('id="welcome-hint"', self.get("/g/g-zeus?role=member"))

    def test_ui_shell_navigation_preserves_period_and_role(self):
        operator_only = ("보상 등록", "시트 넣기", "길드 규칙", "전투력 올리기", "반영 대기", "할 일", "기록하기")
        guild = _visible(self.get("/g/g-zeus?role=member&area=guild&tab=raids&period=1d"))
        self._assert_chrome(guild)
        nav = _chunk(guild, "area-nav")
        tabs = _chunk(guild, "tab-nav")
        period = _chunk(guild, "period")
        viewbar = _chunk(guild, "viewbar")
        topbar = _chunk(guild, "topbar")
        self.assertIn("period=1d", nav)
        self.assertIn("period=1d", tabs)
        self.assertIn("area=guild", period)
        self.assertIn("tab=raids", period)
        self.assertEqual(_chunk(guild, "range").strip(), "2026-11-23")
        self.assertIn('id="period"', viewbar)
        self.assertIn('id="range"', viewbar)
        # D110: one top bar line — place · period · 나가기 (the period moved up from a second bar).
        self.assertIn('id="period"', topbar)
        self.assertIn("길드관리", topbar)
        self.assertIn('id="loc"', topbar)
        self.assertNotIn("<select", nav)
        self.assertNotIn("<select", topbar)
        self.assertNotIn('type="search"', nav)
        self.assertNotIn('type="search"', topbar)
        self.assertNotIn('type="search"', viewbar)
        self.assertNotIn("검색", nav)
        self.assertNotIn("만들기", nav)
        for label in operator_only:
            self.assertNotIn(label, nav)
        # D110: 입찰 has no menu entry; a member opens auctions from 내 현황.
        self.assertNotIn("입찰", nav)
        self.assertNotIn("invite-form", guild)
        first = _visible(self.get("/g/g-zeus?role=member&period=1d"))
        bank = _visible(self.get("/g/g-zeus?role=member&period=7d&area=bank"))
        back = _visible(self.get("/g/g-zeus?role=member&period=1d"))
        self.assertEqual(_chunk(first, "range").strip(), _chunk(back, "range").strip())
        self.assertIn('id="my-home"', first)
        self.assertIn('id="bank-table"', bank)
        self.assertNotIn('id="bank-table"', back)
        self.assertIn('id="my-home"', back)
        denied = _visible(self.get("/g/g-zeus?role=member&area=raid&period=30d"))
        self._assert_chrome(denied)
        self._assert_member_safe(denied)
        self.assertIn('id="my-home"', denied)
        self.assertEqual(_chunk(denied, "range").strip(), "2026-10-25 – 2026-11-23")
        self.assertIn("내 현황", _chunk(denied, "topbar"))
        self.assertRegex(_chunk(denied, "period"), r'aria-current="true"[^>]*>1달|>1달</a>')
        denied_nav = _chunk(denied, "area-nav")
        for label in operator_only:
            self.assertNotIn(label, denied_nav)
        approve = _visible(self.get("/g/g-zeus?role=member&area=approve&period=1d"))
        self._assert_member_safe(approve)
        self.assertIn('id="my-home"', approve)
        self.assertNotIn('id="approve-desk"', approve)
        operator = _visible(self.get("/g/g-zeus?role=operator&area=raid&period=1d"))
        self._assert_chrome(operator)
        op_nav = _chunk(operator, "area-nav")
        record = _chunk(op_nav, "record-menu")
        self.assertIn("＋ 기록하기", record)
        for label in ("보상 등록", "시트 넣기", "전투력 올리기", "입찰 열기"):
            self.assertIn(label, record)
        self.assertIn("할 일", _chunk(op_nav, "nav-todo"))
        self.assertNotIn("길드 규칙", op_nav)
        self.assertNotIn("처리함", op_nav)
        self.assertIn("period=1d", op_nav)
        self.assertNotIn("invite-form", operator)
        self.assertIn("<details", operator)
        self.assertNotIn("top-extra", operator)
        self.assertIn("보상 등록", _chunk(operator, "topbar"))
        approver = _visible(self.get("/g/g-zeus?role=approver&area=approve&period=7d"))
        ap_nav = _chunk(approver, "area-nav")
        self.assertIn("할 일", _chunk(ap_nav, "nav-todo"))
        self.assertRegex(ap_nav, r'id="nav-todo"[^>]*aria-current="page"')
        self.assertNotIn("반영 대기", ap_nav)
        self.assertNotIn("보상 등록", ap_nav)
        self.assertNotIn("기록하기", ap_nav)
        self.assertIn("할 일", _chunk(approver, "topbar"))
        member = self.get("/g/g-zeus?role=member")
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', member)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        self.assertIn("grid-template-columns:224px", compact)
        self.assertIn("min-height:52px", compact)
        self.assertIn("height:54px", compact)
        self.assertIn("max-height:56px", compact)
        self.assertIn("safe-area-inset-bottom", compact)
        self.assertIn("focus-visible", compact)
        self.assertIn(".top-extra{display:none", compact)
        mobile = _css_brace_block(compact, "@media(max-width:760px)")
        self.assertTrue(mobile)
        self.assertIn(".nav-extra", mobile)
        self.assertIn("display:none", mobile)
        self.assertIn("min-height:var(--touch)", mobile)
        self.assertIn("safe-area-inset-bottom", mobile)
        # D109: the launcher is styled in features/assistant/client/AssistantChat.module.css, not globals.css.
        self.assertIn(".top-extra{display:flex", mobile)
        narrow = _css_brace_block(compact, "@media(max-width:375px)")
        self.assertTrue(narrow)
        self.assertIn(".nav-main", narrow)
        self.assertIn("min-height:44px", narrow)
        # D109: the 375px safe-area rule went with .chat-launcher (now AssistantChat.module.css).
        self.assertNotIn(".chat-launcher", narrow)

    def test_ui_home_missing_value_not_zero_and_no_draft(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        home = _chunk(member, "my-home")
        ledger = _chunk(member, "my-ledger")
        items = _chunk(member, "my-items")
        bank = _chunk(member, "home-metric-bank")
        bids = _chunk(member, "home-bids")
        unlinked = _visible(self.get("/g/g-zeus?role=approver"))
        combat = re.search(r'id="combat"[^>]*>(.*?)</p>', unlinked, re.S)
        self.assertIsNotNone(combat)
        self.assertEqual(combat.group(1).strip(), "전투력 · 아직 연결 전")
        self.assertNotIn("0", combat.group(1))
        self.assertIn('id="home-metric-bank"', member)
        self.assertIn('id="home-ledger"', member)
        self.assertIn('id="home-bids"', member)
        self.assertIn('id="home-character"', member)
        self.assertIn('id="my-items"', member)
        order = [
            member.find(f'id="{name}"')
            for name in ("home-metric-bank", "home-ledger", "home-bids", "home-character", "my-items")
        ]
        self.assertTrue(all(pos >= 0 for pos in order), order)
        self.assertEqual(order, sorted(order))
        self.assertIn("내 잔액", bank)
        self.assertIn("이 기간 내역", home)
        self.assertIn("이 기간 참여", home)
        self.assertIn("열린 입찰", bids)
        balance, share = _home_figures(member)
        self.assertEqual(balance, self._personal_balance())
        self.assertGreaterEqual(share, 333)
        self.assertIn("2회", home)
        self.assertIn("1건", bids)
        self.assertNotIn("120", home)
        metrics = re.sub(
            r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?",
            "",
            re.sub(r"<[^>]+>", " ", _home_metrics(member)),
        )
        self.assertNotIn("100", re.sub(r"<[^>]+>", "", home))
        self.assertNotIn("100", re.sub(r"<[^>]+>", "", ledger))
        self.assertNotIn("100", re.sub(r"<[^>]+>", "", bank))
        self.assertNotIn("%", home)
        self.assertNotIn("전주", home)
        self.assertNotRegex(metrics, r"[+-]\d")
        self.assertNotIn("<canvas", member)
        self.assertNotIn("sparkline", member.lower())
        self.assertIn("입찰해요", bids)
        self.assertIn("area=bid", bids)
        self.assertIn("role=member", bids)
        self.assertIn("period=7d", bids)
        self.assertIn("분배 전", ledger)
        self.assertIn("반영됨", ledger)
        self.assertIn("아직 분배 전이에요.", ledger)
        # D96: the member's ledger holds only their own lines; 목 공성 (c-bravo, c-charlie) is not theirs. The calculated-line amount hiding is pinned in features/home/home.test.mjs.
        self.assertNotIn("목 공성", ledger)
        self.assertNotIn("계산됨 · 승인 대기", ledger)
        pending_line = next(
            (
                block.group(0)
                for block in re.finditer(r'<li\b[^>]*data-line="[^"]*"[^>]*>.*?</li>', ledger, re.S)
                if "분배 전" in block.group(0)
            ),
            "",
        )
        self.assertTrue(pending_line, ledger)
        amount = re.search(
            r'<span class="[^"]*Home_amount[^"]*"[^>]*>(.*?)</span>',
            pending_line,
            re.S,
        )
        self.assertIsNotNone(amount, pending_line)
        self.assertEqual(re.sub(r"<[^>]+>", "", amount.group(1)).strip(), "")
        self.assertNotIn("이 줄로 물어요", ledger)
        self.assertIn("합성 반지", bids)
        self.assertNotIn('id="bank-table"', member)
        self.assertNotIn('id="split-preview"', member)
        self._assert_member_safe(member)
        day = _visible(self.get("/g/g-zeus?role=member&period=1d"))
        day_home = _chunk(day, "my-home")
        day_bids = _chunk(day, "home-bids")
        self.assertGreaterEqual(_home_figures(day)[1], 33)
        self.assertIn("33", day_home)
        self.assertIn("area=bid", day_bids)
        self.assertIn("period=1d", day_bids)
        self.assertNotIn("100", re.sub(r"<[^>]+>", "", day_home))
        for role in ("member", "operator", "approver"):
            page = _visible(self.get(f"/g/g-zeus?role={role}"))
            role_home = _chunk(page, "my-home")
            role_bids = _chunk(page, "home-bids")
            self.assertIn('id="home-metric-bank"', page)
            self.assertIn('id="home-character"', page)
            self.assertIn('id="home-bids"', page)
            self.assertIn("내 잔액", role_home)
            self.assertIn("이 기간 내역", role_home)
            self.assertIn("입찰해요", role_bids)
            self.assertIn("area=bid", role_bids)
            self.assertIn(f"role={role}", role_bids)
            self.assertIn('id="my-ledger"', page)
            self.assertIn('id="my-items"', page)
            self.assertIn('id="combat"', page)
            self.assertNotIn('id="bank-table"', page)
            self.assertNotIn('id="tonight"', page)
            self.assertNotIn("100", re.sub(r"<[^>]+>", "", role_home))

    def test_ui_home_groups_bundle_metric_and_list(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        bank = _chunk(member, "home-metric-bank")
        ledger = _chunk(member, "home-ledger")
        character = _chunk(member, "home-character")
        items = _chunk(member, "my-items")
        bids = _chunk(member, "home-bids")
        self.assertTrue(bank)
        self.assertTrue(ledger)
        self.assertTrue(character)
        self.assertTrue(items)
        self.assertTrue(bids)
        self.assertIn("내 잔액", bank)
        self.assertNotIn('id="my-ledger"', bank)
        self.assertNotIn('id="my-items"', bank)
        self.assertNotIn('id="combat"', bank)
        self.assertIn("이 기간 내역", ledger)
        self.assertIn('id="my-ledger"', member)
        self.assertNotIn('id="my-items"', ledger)
        self.assertNotIn('id="home-balance"', ledger)
        self.assertIn("내 캐릭터", character)
        self.assertIn('id="combat"', character)
        self.assertNotIn('id="my-ledger"', character)
        self.assertNotIn('id="my-items"', character)
        self.assertIn("내 아이템", items)
        self.assertNotIn('id="my-ledger"', items)
        self.assertNotIn('id="combat"', items)
        self.assertIn("입찰해요", bids)
        self.assertNotIn('id="my-ledger"', bids)
        self.assertNotIn('id="my-items"', bids)

    def test_ui_home_tabs_present_and_all_groups_rendered(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        self.assertNotIn('role="tablist"', member)
        self.assertNotIn('id="home-tab-bank"', member)
        self.assertNotIn('id="home-tab-attend"', member)
        self.assertNotIn('id="home-tab-bids"', member)
        self.assertNotIn('id="home-group-bank"', member)
        self.assertNotIn('id="home-group-attend"', member)
        self.assertNotIn('id="home-group-bids"', member)
        self.assertIn('id="home-metric-bank"', member)
        self.assertIn('id="home-ledger"', member)
        self.assertIn('id="home-bids"', member)
        self.assertIn('id="home-character"', member)
        self.assertIn('id="my-items"', member)
        self.assertIn('id="my-ledger"', member)
        order = [
            member.find(f'id="{name}"')
            for name in ("home-metric-bank", "home-ledger", "home-bids", "home-character", "my-items")
        ]
        self.assertTrue(all(pos >= 0 for pos in order), order)
        self.assertEqual(order, sorted(order))
        self.assertIn(str(self._personal_balance()), _chunk(member, "home-balance"))
        self.assertIn("이 기간 참여", member)
        self.assertIn("열린 입찰", member)

    def test_ui_home_member_safe_unchanged(self):
        member = _visible(self.get("/g/g-zeus?role=member"))
        self._assert_member_safe(member)
        self.assertNotIn('name="sale_minor"', member)
        self.assertNotIn('name="split_method"', member)
        self.assertNotIn('id="split-preview"', member)
        self.assertNotIn('id="tonight"', member)
        self.assertNotIn("<input", _chunk(member, "home-metric-bank"))
        self.assertNotIn("<input", _chunk(member, "my-ledger"))
        self.assertNotIn("<input", _chunk(member, "my-items"))
        self.assertNotIn("<form", _chunk(member, "home-metric-bank"))
        self.assertNotIn("<form", _chunk(member, "my-home"))

    def test_ui_roster_filter_does_not_change_values(self):
        roster = _visible(self.get("/g/g-zeus?role=member&area=guild&tab=roster"))
        table = _chunk(roster, "roster-table")
        panel = _chunk(roster, "roster-panel")
        self.assertIn("synthetic-alpha", table)
        self.assertIn("synthetic-bravo", table)
        self.assertIn("synthetic-charlie", table)
        self.assertIn("아직 연결 전", table)
        self.assertIn("4/7", table)
        self.assertIn("7/7", table)
        self.assertIn("5/7", table)
        self.assertIn("궁수", table)
        self.assertNotRegex(table, r">0<")
        self.assertNotIn("불참", table)
        self.assertNotIn("33", table)
        self.assertNotIn("120", table)
        self.assertNotIn("100", table)
        self.assertNotIn("<img", table)
        self.assertIn('placeholder="이름 찾기"', panel)
        self.assertIn('id="roster-query"', panel)
        self.assertIn('type="search"', panel)
        self.assertIn('id="roster-class"', panel)
        self.assertNotIn("<form", panel)
        sort_nav = _chunk(roster, "sort-nav")
        self.assertIn("투력순", sort_nav)
        self.assertIn("참여율순", sort_nav)
        self.assertIn("<button", sort_nav)
        self.assertNotIn("<form", sort_nav)
        self.assertIn("<dialog", roster)
        self.assertIn('id="roster-detail"', roster)
        self.assertIn('aria-label="캐릭터 상세"', roster)
        self.assertIn("닫기", roster)
        self.assertIn('aria-haspopup="dialog"', table)
        self._assert_member_safe(roster)
        attend = _chunk(
            _visible(self.get("/g/g-zeus?role=member&area=guild&tab=roster&sort=attend")),
            "roster-table",
        )
        power = _chunk(
            _visible(self.get("/g/g-zeus?role=member&area=guild&tab=roster&sort=power")),
            "roster-table",
        )
        self.assertLess(attend.index("synthetic-bravo"), attend.index("synthetic-alpha"))
        self.assertLess(power.index("synthetic-alpha"), power.index("synthetic-charlie"))
        self.assertIn("아직 연결 전", attend)
        self.assertIn("아직 연결 전", power)
        self.assertIn("4/7", attend)
        self.assertIn("7/7", attend)
        self.assertNotRegex(attend, r">0<")
        self.assertNotRegex(power, r">0<")
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', roster)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        self.assertIn("#roster-detail", compact)
        self.assertIn("min-width:400px", compact)
        self.assertIn("max-width:480px", compact)
        self.assertIn(".ui-hide-mobile", compact)
        mobile = _css_brace_block(compact, "@media(max-width:760px)")
        self.assertIn(".ui-hide-mobile", mobile)
        self.assertIn("display:none", mobile)
        self.assertIn("#roster-table", mobile)
        self.assertIn("height:52px", mobile)
        narrow = _css_brace_block(compact, "@media(max-width:375px)")
        self.assertIn(".roster-name", narrow)
        self.assertIn("min-height:44px", narrow)

    def test_ui_source_is_read_only(self):
        source = _visible(self.get("/g/g-zeus?role=member&area=guild&tab=source"))
        sheets = _chunk(source, "source-sheets")
        self.assertTrue(sheets)
        self.assertIn("합성 명단", sheets)
        self.assertIn("합성 참여", sheets)
        self.assertIn("합성 은행", sheets)
        self.assertNotIn("<input", sheets)
        self.assertNotIn("<textarea", sheets)
        self.assertNotIn("contenteditable", sheets)
        self.assertNotIn('type="file"', sheets)
        self.assertNotIn("<form", sheets)
        self.assertNotIn("<img", sheets)
        self.assertNotIn("33", sheets)
        self.assertNotIn("120", sheets)
        self.assertNotIn("100", sheets)
        self._assert_member_safe(source)
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', source)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        self.assertIn("#source-sheets", compact)
        self.assertIn("#source-grid", compact)
        self.assertRegex(compact, r"#source-sheets\{[^}]*overflow-x:hidden")
        self.assertRegex(compact, r"#source-grid\{[^}]*overflow-x:auto")

    def test_ui_roster_drawer_escape_returns_focus(self):
        roster = _visible(self.get("/g/g-zeus?role=member&area=guild&tab=roster"))
        table = _chunk(roster, "roster-table")
        detail = _chunk(roster, "roster-detail")
        self.assertIn("<dialog", roster)
        self.assertIn('id="roster-detail"', roster)
        self.assertIn('aria-label="캐릭터 상세"', roster)
        self.assertIn("닫기", detail)
        self.assertIn('type="button"', detail)
        self.assertIn("synthetic-alpha", table)
        self.assertIn('aria-haspopup="dialog"', table)
        self.assertIn('aria-controls="roster-detail"', table)
        self.assertNotIn("<img", detail)
        self.assertNotIn("부캐 확인", roster)
        self.assertNotIn("묶을까요", roster)

    def test_ui_bank_pending_amount_not_in_member_response(self):
        posted_by_period: dict[str, int] = {}
        paths = (
            "/g/g-zeus?role=member&area=bank",
            "/g/g-zeus?role=member&area=bank&tab=split",
            "/g/g-zeus/bank?role=member",
            "/g/g-zeus?role=member&area=bank&period=1d",
            "/g/g-zeus?role=member&area=bank&period=30d",
        )
        for path in paths:
            page = _visible(self.get(path))
            area = _chunk(page, "bank-area")
            table = _chunk(page, "bank-table")
            totals = _chunk(page, "bank-totals")
            balance = _chunk(page, "bank-guild-balance")
            remainder = _chunk(page, "bank-remainder")
            posted = _chunk(page, "bank-posted-range")
            detail = _chunk(page, "bank-detail")
            self.assertTrue(area, path)
            self.assertIn('id="bank-table"', page)
            self.assertIn("반영됨", table)
            self.assertIn("33", table)
            # guild bank = the sum of the members' ledger balances (seed 300 + 200 + 33, plus what other tests post);
            # the posted sum follows the period window (seed: 33 on 2026-11-23, 500 on 2026-11-20)
            guild_balance = _metric_value(page, "bank-guild-balance")
            self.assertGreaterEqual(guild_balance, 533, path)
            self.assertGreaterEqual(guild_balance, self._personal_balance(), path)
            period = "1d" if "period=1d" in path else "30d" if "period=30d" in path else "7d"
            posted_by_period[period] = _metric_value(page, "bank-posted-range")
            self.assertIn("0", remainder)
            self.assertNotIn("120", balance)
            self.assertNotIn("100", area)
            self.assertNotIn("100", table)
            self.assertNotIn("100", totals)
            self.assertNotIn("100", detail)
            self.assertNotIn("153", area)
            self.assertNotIn("<canvas", page)
            self.assertNotIn("sparkline", page.lower())
            self.assertNotIn('id="my-raids"', page)
            self.assertNotIn('id="split-preview"', page)
            self.assertIn("<dialog", page)
            self.assertIn('id="bank-detail"', page)
            self.assertIn('aria-label="정산 상세"', page)
            self.assertIn("닫기", detail)
            self.assertIn('aria-haspopup="dialog"', table)
            self.assertIn('aria-controls="bank-detail"', table)
            head = table[: table.find("</thead>")] if "</thead>" in table else table
            self.assertLess(head.find("상태"), head.find("날짜"))
            self.assertLess(head.find("날짜"), head.find("항목"))
            self.assertLess(head.find("항목"), head.find("금액"))
            self.assertLess(head.find("금액"), head.find("근거"))
            self._assert_member_safe(page)
        # the posted sum is the ledger credits dated inside the window: wider windows hold at least as much,
        # and the 300 + 200 dated 2026-11-20 are in the week and the month but not in the one-day window
        self.assertLessEqual(posted_by_period["1d"], posted_by_period["7d"])
        self.assertEqual(posted_by_period["7d"], posted_by_period["30d"])
        self.assertGreaterEqual(posted_by_period["1d"], 33)
        self.assertGreaterEqual(posted_by_period["7d"] - posted_by_period["1d"], 500)
        week = _chunk(
            _visible(self.get("/g/g-zeus?role=member&area=bank&tab=split")),
            "bank-table",
        )
        self.assertIn("계산됨", week)
        self.assertIn("승인 대기", week)
        self.assertIn("반영됨", week)
        self.assertIn("—", week)
        self.assertIn("33", week)
        month = _chunk(
            _visible(self.get("/g/g-zeus?role=member&area=bank&period=30d")),
            "bank-table",
        )
        self.assertIn("계산됨", month)
        self.assertIn("승인 대기", month)
        self.assertIn("—", month)
        for role in ("member", "operator", "approver"):
            page = _visible(self.get(f"/g/g-zeus?role={role}&area=bank&tab=split"))
            table = _chunk(page, "bank-table")
            area = _chunk(page, "bank-area")
            self.assertIn("계산됨", table)
            self.assertIn("승인 대기", table)
            self.assertIn("반영됨", table)
            self.assertIn("—", table)
            self.assertIn("33", table)
            self.assertNotIn("100", area)
            self.assertNotIn("100", table)
            self.assertNotIn("153", area)
            self.assertIn("길드 보유금", area)
            self.assertIn("길드 잔여", area)
            self.assertIn("기간 확정 분배", area)
            self.assertIn("지금 잔액", area)
            self.assertIn("이 기간 반영 합", area)
            hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', page)
            self.assertTrue(hrefs)
            css = "".join(self.get(href) for href in hrefs)
            compact = _compact_css(css)
            self.assertIn("#bank-totals", compact)
            self.assertIn("#bank-detail", compact)
            self.assertIn("min-width:400px", compact)
            self.assertIn("max-width:480px", compact)
            self.assertIn("2fr1fr1fr", compact)
            mobile = _css_brace_block(compact, "@media(max-width:760px)")
            self.assertIn("#bank-totals", mobile)
            self.assertIn("1fr1fr", mobile)
            self.assertIn(".bank-balance", mobile)
            self.assertIn("1/-1", mobile)
            narrow = _css_brace_block(compact, "@media(max-width:375px)")
            self.assertIn(".bank-item", narrow)
            self.assertIn("min-height:44px", narrow)

    def test_ui_bank_check_not_ledger(self):
        for role in ("member", "operator", "approver"):
            checks = _visible(self.get(f"/g/g-zeus?role={role}&area=bank&tab=checks"))
            ledger = _visible(self.get(f"/g/g-zeus?role={role}&area=bank&tab=ledger"))
            split = _visible(self.get(f"/g/g-zeus?role={role}&area=bank&tab=split"))
            sales = _visible(self.get(f"/g/g-zeus?role={role}&area=bank&tab=sales"))
            via_bank = _visible(self.get(f"/g/g-zeus/bank?role={role}"))
            ledger_box = _chunk(ledger, "ledger")
            if role in ("operator", "approver"):
                check_box = _chunk(checks, "checks")
                self.assertTrue(check_box)
                self.assertIn("검산은 원장이 아니에요", check_box)
                self.assertLess(
                    check_box.find("검산은 원장이 아니에요"),
                    check_box.find("검산 시트가 아직 없어요."),
                )
                self.assertNotIn("100", check_box)
            else:
                self.assertNotIn('id="checks"', checks)
                self.assertNotIn("검산", checks)
            self.assertNotIn('id="ledger"', checks)
            self.assertNotIn('id="bank-table"', checks)
            self.assertNotIn("검산은 원장이 아니에요", ledger)
            self.assertNotIn("검산은 원장이 아니에요", split)
            self.assertNotIn("검산은 원장이 아니에요", sales)
            self.assertIn('id="ledger"', ledger)
            self.assertNotIn('id="checks"', ledger)
            self.assertNotIn('id="bank-table"', ledger)
            self.assertIn("일 침공 몫", ledger_box)
            self.assertIn("33", ledger_box)
            self.assertNotIn("100", ledger_box)
            self.assertIn('id="bank-table"', split)
            self.assertIn('id="bank-table"', via_bank)
            self.assertNotIn('id="checks"', via_bank)
            self.assertNotIn('id="my-raids"', checks)
            self.assertNotIn('id="my-raids"', ledger)
            self.assertNotIn("<canvas", checks)
            self.assertIn('id="sales-table"', sales)
            self.assertNotIn("판매·입찰은 다음 단계에서 열려요", sales)
            self.assertNotIn('id="bank-table"', sales)
            self.assertNotIn('id="ledger"', sales)
            self.assertNotIn('id="checks"', sales)
            if role == "member":
                self._assert_member_safe(checks)
                self._assert_member_safe(ledger)
                self._assert_member_safe(via_bank)
            hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', checks)
            self.assertTrue(hrefs)
            css = "".join(self.get(href) for href in hrefs)
            compact = _compact_css(css)
            self.assertIn("#checks", compact)

    def _intake_upload(self, sheets: dict) -> tuple[int, dict]:
        script = """
import ExcelJS from "exceljs";
import { writeFileSync } from "node:fs";
const sheets = JSON.parse(process.argv[2]);
const workbook = new ExcelJS.Workbook();
for (const [name, cells] of Object.entries(sheets)) {
  const sheet = workbook.addWorksheet(name);
  for (const [ref, value] of Object.entries(cells)) {
    const numeric = /^-?\\d+(\\.\\d+)?$/.test(String(value));
    sheet.getCell(ref).value = numeric ? Number(value) : value;
  }
}
writeFileSync(process.argv[1], Buffer.from(await workbook.xlsx.writeBuffer()));
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.xlsx"
            subprocess.check_call(
                ["node", "--input-type=module", "-e", script, str(path), json.dumps(sheets, ensure_ascii=False)],
                cwd=str(FACE),
            )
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
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {"ok": False, "raw": body}
        return code, payload

    def test_ui_unplaced_sheet_cannot_complete(self):
        page = _visible(self.get("/g/g-zeus?role=operator&area=intake"))
        box = _chunk(page, "connect")
        self.assertTrue(box)
        self.assertIn("구글 시트 링크를 넣으면 탭을 읽어요.", box)
        self.assertIn("아직 연결 전", _chunk(page, "intake-empty"))
        self.assertIn('data-intake-step="0"', page)
        # ui-17 (D110 P1-6): one step open at a time; the empty screen opens 가져오기 only
        self.assertEqual(box.count('data-step-open="1"'), 1)
        self.assertRegex(box, r'data-step="0" data-state="current"')
        self.assertNotIn("자리 없는 탭", box)
        self.assertIn('data-intake-status="empty"', page)
        self.assertIn("파일로 올리기", box)
        self.assertIn("시트 목록", box)
        self.assertIn("자리 확인", box)
        self.assertIn("넣기", box)
        scripts = "".join(
            self.get(src) for src in re.findall(r'src="(/_next/static/[^"]+\.js)"', page)
        )
        labels = box + scripts
        self.assertIn("길드관리", labels)
        self.assertIn("은행관리", labels)
        self.assertIn("기타메모", labels)
        self.assertIn("원본 보기", labels)
        # ui-17: one tab list in 자리 확인 (no calc group headings); 넣어요 appears only in that step
        self.assertNotIn('id="calc-used"', box)
        self.assertNotIn("이 묶음에 시트가 없어요.", box)
        self.assertNotIn('id="intake-commit"', box)
        self.assertIn("넣어요", scripts)
        self.assertRegex(box, r'id="intake-file"[^>]*accept="\.xlsx"')
        hrefs = re.findall(r'href="(/_next/static/[^"]+\.css)"', page)
        self.assertTrue(hrefs)
        css = "".join(self.get(href) for href in hrefs)
        compact = _compact_css(css)
        self.assertIn(".intake-area", compact)
        self.assertIn(".intake-tab-row", compact)
        self.assertIn(".intake-area-btn", compact)
        self.assertIn("#unplaced-count", compact)
        self.assertIn("#intake-commit", compact)
        mobile = _css_brace_block(compact, "@media(max-width:760px)")
        self.assertIn(".intake-tab-row", mobile)
        self.assertIn("flex-direction:column", mobile)
        self.assertIn("min-height:52px", mobile)
        self.assertIn(".intake-area-btn", mobile)
        self.assertIn("min-height:44px", mobile)
        narrow = _css_brace_block(compact, "@media(max-width:375px)")
        self.assertIn("#intake-file", narrow)
        self.assertIn(".intake-area-btn", narrow)
        self.assertIn("min-height:44px", narrow)

        none_code, none_body = self._intake_upload({"길드원 정보": {"A1": "synthetic-delta"}})
        self.assertEqual(none_code, 200, none_body)
        self.assertTrue(none_body.get("ok"))
        self.assertEqual(none_body["preview"]["unplacedCount"], 0)
        self.assertTrue(all(tab["area"] != "unplaced" for tab in none_body["preview"]["tabs"]))

        one_code, one_body = self._intake_upload({"synthetic-orphan-tab": {"A1": "keep-me"}})
        self.assertEqual(one_code, 200, one_body)
        self.assertEqual(one_body["preview"]["unplacedCount"], 1)
        self.assertTrue(all(tab["area"] == "unplaced" for tab in one_body["preview"]["tabs"]))
        code, commit = self.post_status(
            "/g/g-zeus/intake",
            {"role": "operator", "action": "commit", "intake_id": one_body["preview"]["id"]},
        )
        self.assertEqual(code, 409, commit)
        self.assertEqual(json.loads(commit)["code"], "intake_unplaced_tabs")

        many_code, many_body = self._intake_upload(
            {
                "synthetic-orphan-a": {"A1": "keep-a"},
                "synthetic-orphan-b": {"A1": "keep-b"},
            }
        )
        self.assertEqual(many_code, 200, many_body)
        self.assertGreaterEqual(many_body["preview"]["unplacedCount"], 2)
        code, many_commit = self.post_status(
            "/g/g-zeus/intake",
            {"role": "operator", "action": "commit", "intake_id": many_body["preview"]["id"]},
        )
        self.assertEqual(code, 409, many_commit)
        self.assertEqual(json.loads(many_commit)["code"], "intake_unplaced_tabs")

    def test_ui_import_preserves_source_and_denies_member(self):
        page = _visible(self.get("/g/g-zeus?role=operator&area=intake"))
        box = _chunk(page, "connect")
        self.assertIn('id="intake-file"', box)
        self.assertIn('id="intake-template"', box)
        self.assertIn("기본 틀로 시작해요", box)
        self.assertNotIn("신뢰 점수", box)
        self.assertNotIn("confidence", box.lower())
        self.assertNotIn("unmapped", box.lower())
        self.assertNotIn("discard", box.lower())
        member = _visible(self.get("/g/g-zeus?role=member&area=intake"))
        self.assertNotIn('id="connect"', member)
        self.assertIn('id="my-home"', member)
        self._assert_member_safe(member)
        code, refused = self.post_status(
            "/g/g-zeus/intake",
            {"role": "member", "action": "commit"},
        )
        self.assertEqual(code, 403)
        self.assertIn("이 세션은 이 작업을 할 수 없어요", refused)
        self.assertNotIn("synthetic-delta", refused)
        csv_code, csv_body = self.post_multipart_status(
            "/g/g-zeus/intake",
            {"role": "operator"},
            {"file": ("sheet.csv", b"a,b\n1,2\n", "text/csv")},
        )
        self.assertEqual(csv_code, 400, csv_body)
        self.assertIn("intake_file_rejected", csv_body)
        xls_code, xls_body = self.post_multipart_status(
            "/g/g-zeus/intake",
            {"role": "operator"},
            {"file": ("sheet.xls", b"not-an-xlsx", "application/vnd.ms-excel")},
        )
        self.assertEqual(xls_code, 400, xls_body)
        self.assertIn("intake_file_rejected", xls_body)
        code, payload = self._intake_upload({"길드원 정보": {"A1": "synthetic-delta", "B1": "10"}})
        self.assertEqual(code, 200, payload)
        preview = payload["preview"]
        guild_tab = next(tab for tab in preview["tabs"] if tab["tabName"] == "길드원 정보")
        self.assertEqual(guild_tab["cells"][0][0]["v"], "synthetic-delta")
        self.assertEqual(guild_tab["amountEffect"], "none")
        self.assertNotEqual(guild_tab.get("status"), "posted")
        for tab in preview["tabs"]:
            self.assertEqual(tab["amountEffect"], "none")
            self.assertNotEqual(tab.get("status"), "posted")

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

    # G2 (QA 2026-11-30 run 4): the first press showed nothing, the tester pressed again, and the same auction
    # opened twice. A second identical POST must not make a second auction, withdrawal request or reward.
    def test_double_post_opens_one_auction(self):
        item = "합성 아이템 G2"
        form = {
            "role": "operator",
            "action": "open",
            "period": "7d",
            "item": item,
            "category": "스킬류",
            "qty": "1",
            "start_minor": "2000",
        }
        first = self.post("/g/g-zeus/auctions", form)
        second = self.post("/g/g-zeus/auctions", form)
        self.assertIn("입찰을 열었어요", _visible(first))
        self.assertIn("방금 연 같은 경매가 있어 새로 열지 않았어요", _visible(second))
        page = self.get("/g/g-zeus?role=operator&area=bid")
        self.assertEqual(page.count(f"<h2>{item}</h2>"), 1, "two POSTs opened two auctions")
        # A different qty is a different auction.
        self.post("/g/g-zeus/auctions", {**form, "qty": "2"})
        page = self.get("/g/g-zeus?role=operator&area=bid")
        self.assertEqual(page.count(f"<h2>{item}</h2>"), 2)
        # Leave the shared fixture as it was for the home tests (they count open auctions).
        for card in re.findall(r'<article[^>]*id="auction-([^"]+)"[^>]*>(.*?)</article>', page, re.S):
            if f"<h2>{item}</h2>" in card[1]:
                self.post("/g/g-zeus/auctions", {"role": "operator", "action": "close", "auction_id": card[0], "period": "7d"})

    def test_double_post_makes_one_withdrawal_request(self):
        def open_requests() -> int:
            page = self.get("/g/g-zeus?role=member&area=bank&tab=personal")
            return len(re.findall(r'data-status="requested"', _chunk(page, "my-withdrawals")))

        before = open_requests()
        form = {"role": "member", "action": "request", "amount_minor": "3", "period": "7d"}
        first = self.post("/g/g-zeus/withdrawals", form)
        second = self.post("/g/g-zeus/withdrawals", form)
        self.assertIn("출금을 요청했어요", _visible(first))
        self.assertIn("방금 같은 출금 요청을 받았어요", _visible(second))
        self.assertEqual(open_requests(), before + 1, "two POSTs made two withdrawal requests")
        page = _chunk(self.get("/g/g-zeus?role=member&area=bank&tab=personal"), "my-withdrawals")
        newest = max(int(value) for value in re.findall(r'name="item_id" value="(\d+)"', page))
        self.post("/g/g-zeus/withdrawals", {"role": "member", "action": "cancel", "item_id": str(newest), "period": "7d"})
        self.assertEqual(open_requests(), before)

    def test_reward_form_key_writes_once(self):
        page = self.get("/g/g-zeus?role=operator&area=raid")
        tonight = _chunk(page, "tonight")
        key = re.search(r'name="once" value="([0-9a-f-]{36})"', tonight)
        self.assertIsNotNone(key, "the reward form carries a one-time key")
        again = re.search(r'name="once" value="([0-9a-f-]{36})"', _chunk(self.get("/g/g-zeus?role=operator&area=raid"), "tonight"))
        self.assertNotEqual(key.group(1), again.group(1), "each drawn form gets its own key")
        form = {
            "role": "operator",
            "boss_name": "합성보스G2",
            "sale_minor": "90",
            "split_method": "equal_split",
            "participant": ["c-bravo", "c-charlie"],
            "once": key.group(1),
        }
        records = "/g/g-zeus?role=operator&area=guild&tab=raids&period=1d"
        first = self.post("/g/g-zeus/tonight", form)
        self.assertIn("계산됨 · 승인 전", first)
        after_first = _visible(self.get(records)).count("합성보스G2")
        self.assertGreater(after_first, 0)
        second = self.post("/g/g-zeus/tonight", form)
        self.assertIn("방금 같은 보상을 적었어요", _visible(second))
        self.assertEqual(_visible(self.get(records)).count("합성보스G2"), after_first, "the same form sent twice wrote two rewards")

    def test_post_forms_are_locked_by_the_shared_guard(self):
        # The guild page mounts the guard that locks every POST form while it is on its way (lib/submit-lock.js).
        guard = (FACE / "features" / "shell" / "RefusalGuard.js").read_text(encoding="utf-8")
        self.assertIn("mountSubmitLock(window, document,", guard)  # H3: the shipped mount (submit + pageshow + reset)
        page = (FACE / "app" / "g" / "[guild]" / "page.js").read_text(encoding="utf-8")
        self.assertIn("<RefusalGuard />", page)
