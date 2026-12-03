"""Seed the public showcase guild g-showcase with real results (D107, 2026-12-02). Synthetic data only.

min (2026-12-02): "해보기보다 결과물들도 같이 있는 것으로 둬야함". The rows are not written by hand: after an SQL reset
(067 showcase_reset) the script drives the deployed app through its own HTTP routes, so ax-agent on the job server
makes the analysis, and the face makes the drafts, the bank rows and the auction:

     1. reset           SQL showcase_reset + seed sessions (operator, approver, member); job server POST /showcase/reset
     2. sheet           upload the synthetic Zeus power book (examples/ax-agent/workbooks/zeus_power.py), wait confirmed
     3. roster          add every sheet name to 명단 (approve_sheet_all), then SQL showcase_link_characters
     4. ratio           apply the sheet's distribution ratio as the analysis read it (operator, D95)
     5. rewards         two direct-entry rewards (분배 비율 / 엔빵), roster confirmed
     6. approve         the approver sends both drafts to the bank
     7. auction         a 스킬류 auction on the first reward, two attendees bid, closed (B11 card, D99)
     8. screenshot      one read of the synthetic power screenshot (examples/ax-agent/screenshots/make_synthetic.py)
     9. operator AI     two questions in one conversation
    10. caps            SQL showcase_usage_clear (the seed's own calls do not eat the visitors' day)
    11. member 내 현황  GET /g/g-showcase as the member; the banner is on the page
    12. pending draft   one more reward left unapproved so the approver has one 할 일

It prints step names, statuses and counts only: never a token, a cookie, a name or an amount.

    product/bin/guildops-showcase-seed https://guildops-gray.vercel.app          # SQL on the linked ax-guildops
    product/bin/guildops-showcase-seed http://127.0.0.1:3466 --dsn postgres://postgres@127.0.0.1:5432/guildops
    product/bin/guildops-showcase-seed http://127.0.0.1:3466 --dry-run           # local stack, sessions from /try

The job server folder reset needs GUILDOPS_JOB_URL and GUILDOPS_JOB_TOKEN in the environment (skipped without them).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
GUILD = "g-showcase"
ROLES = ("operator", "approver", "member")
PENDING_BOSS = "합성 보스 C"
CHUNK = 1024 * 1024
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
QUESTIONS = (
    "이번 시트에서 분배 비율은 어떻게 읽혔어요?",
    "명단에서 전투력이 비어 있는 사람이 있나요?",
)
SUBMIT_HEADER = "x-guildops-submit"


class SeedError(RuntimeError):
    """A step that did not reach its result. The message is a code or a status, never a value from the guild."""


# ---------------------------------------------------------------- SQL


def _local_dsn(dsn: str) -> bool:
    return bool(re.match(r"^postgres(ql)?://[^@]*@(127\.0\.0\.1|localhost)(:\d+)?/", dsn or ""))


@dataclass
class Sql:
    """Runs the owner-only 067 helpers. `supabase`: the linked ax-guildops through product/bin/guildops-supabase.
    `dsn`: a localhost Postgres through psql. `none`: no SQL (dry run against a local stack; sessions from /try)."""

    mode: str
    dsn: str = ""
    runner: Callable[[list[str], str], subprocess.CompletedProcess] | None = None
    log: list[str] = field(default_factory=list)

    def run(self, statement: str) -> str:
        self.log.append(statement.split("(")[0].strip())
        if self.mode == "none":
            return ""
        with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as handle:
            handle.write(statement.rstrip(";") + ";\n")
            path = handle.name
        try:
            os.chmod(path, 0o600)
            if self.mode == "dsn":
                if not _local_dsn(self.dsn):
                    raise SeedError("dsn_not_local")
                cmd = ["psql", self.dsn, "-v", "ON_ERROR_STOP=1", "-At", "-q", "-f", path]
            else:
                cmd = [str(ROOT / "product" / "bin" / "guildops-supabase"), "db", "query", "--linked", "--agent=yes", "--yes",
                       "--workdir", str(ROOT / "product" / "db"), "--file", path]
            run = self.runner or (lambda argv, _p: subprocess.run(argv, capture_output=True, text=True))
            res = run(cmd, path)
        finally:
            os.unlink(path)
        text = (res.stdout or "") + (res.stderr or "")
        if res.returncode != 0 or re.search(r"\berror\b", text, re.IGNORECASE):
            raise SeedError("sql_failed")
        return res.stdout or ""


# ---------------------------------------------------------------- HTTP


class FormScraper(HTMLParser):
    """The inputs of every <form>: action, and (name, value) pairs a browser would send without changes."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms: list[dict] = []
        self._form: dict | None = None
        self._select: str | None = None
        self._select_first: str | None = None
        self._select_chosen = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        if tag == "form":
            self._form = {"action": a.get("action", ""), "id": a.get("id", ""), "fields": [], "checkboxes": []}
            self.forms.append(self._form)
        elif self._form is None:
            return
        elif tag == "input" and a.get("name"):
            kind = a.get("type", "text").lower()
            if kind in ("checkbox", "radio"):
                self._form["checkboxes"].append((a["name"], a.get("value", "on"), "checked" in a))
                if "checked" in a:
                    self._form["fields"].append((a["name"], a.get("value", "on")))
            elif kind not in ("submit", "button", "file", "image", "reset"):
                self._form["fields"].append((a["name"], a.get("value", "")))
        elif tag == "select" and a.get("name"):
            self._select, self._select_first, self._select_chosen = a["name"], None, False
        elif tag == "option" and self._select:
            value = a.get("value", "")
            if self._select_first is None:
                self._select_first = value
            if "selected" in a and not self._select_chosen:
                self._form["fields"].append((self._select, value))
                self._select_chosen = True

    def handle_endtag(self, tag):
        if tag == "select" and self._select and self._form is not None:
            if not self._select_chosen and self._select_first is not None:
                self._form["fields"].append((self._select, self._select_first))
            self._select = None
        elif tag == "form":
            self._form = None


def forms_of(html: str) -> list[dict]:
    parser = FormScraper()
    parser.feed(html)
    return parser.forms


def multipart(fields: list[tuple[str, str]], files: list[tuple[str, str, bytes, str]] = ()) -> tuple[bytes, str]:
    boundary = "----guildops-seed-" + secrets.token_hex(12)
    out = bytearray()
    for name, value in fields:
        out += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n".encode()
        out += str(value).encode("utf-8") + b"\r\n"
    for name, filename, data, ctype in files:
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode()
        out += data + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


@dataclass
class Answer:
    status: int
    headers: dict
    body: bytes

    def json(self):
        try:
            return json.loads(self.body.decode("utf-8") or "null")
        except ValueError:
            return None

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # the 303s are read, not followed
        return None


class Face:
    """The deployed face, as one role. Same-origin headers on every request; the session cookie under both names."""

    def __init__(self, base: str, token: str, timeout: float = 120.0):
        self.base = base.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.opener = urllib.request.build_opener(NoRedirect)

    def request(self, method: str, path: str, *, data: bytes | None = None, ctype: str | None = None,
                headers: dict | None = None, timeout: float | None = None) -> Answer:
        head = {
            "Origin": self.base,
            "Sec-Fetch-Site": "same-origin",
            "User-Agent": "guildops-showcase-seed",
            "Cookie": f"__Host-go_session={self.token}; go_session={self.token}",
        }
        if ctype:
            head["Content-Type"] = ctype
        head.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=head)
        try:
            with self.opener.open(req, timeout=timeout or self.timeout) as res:
                return Answer(res.status, {k.lower(): v for k, v in res.headers.items()}, res.read())
        except urllib.error.HTTPError as err:
            return Answer(err.code, {k.lower(): v for k, v in (err.headers or {}).items()}, err.read() or b"")

    def get(self, path: str, **kw) -> Answer:
        return self.request("GET", path, **kw)

    def form(self, path: str, fields: list[tuple[str, str]]) -> dict:
        """A form post as the page's submit lock sends it: JSON {location, notice} back instead of the 303."""
        body, ctype = multipart(fields)
        res = self.request("POST", path, data=body, ctype=ctype, headers={SUBMIT_HEADER: "1"})
        if res.status == 303:
            location = res.headers.get("location", "")
            notice = urllib.parse.parse_qs(urllib.parse.urlparse(location).query).get("notice", [""])[0]
            return {"location": location, "notice": notice, "status": 303}
        out = res.json()
        if res.status == 200 and isinstance(out, dict) and "location" in out:
            # `notice` here is the sentence the page shows; the code is in the location's query (lib/http.js).
            location = str(out.get("location") or "")
            return {"location": location, "notice": query_of(location, "notice"), "status": 200}
        return {"location": "", "notice": "", "status": res.status, "refused": _refusal_text(res.text)}


def _refusal_text(html: str) -> str:
    match = re.search(r"<h1>(.*?)</h1>", html or "", re.S)
    return re.sub(r"<[^>]+>", "", match.group(1)).strip()[:80] if match else ""


def query_of(location: str, key: str) -> str:
    return urllib.parse.parse_qs(urllib.parse.urlparse(location).query).get(key, [""])[0]


# ---------------------------------------------------------------- the steps


@dataclass
class Seed:
    base: str
    sql: Sql
    out: Callable[[str], None] = print
    job_url: str = ""
    job_token: str = ""
    poll_seconds: float = 5.0
    job_timeout: float = 20 * 60
    dry_run: bool = False
    workdir: Path | None = None
    faces: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)
    steps: list[str] = field(default_factory=list)

    def say(self, step: str, status: str, **counts) -> None:
        self.steps.append(step)
        extra = " ".join(f"{k}={v}" for k, v in counts.items())
        self.out(f"[{len(self.steps):>2}] {step}: {status}{(' ' + extra) if extra else ''}")

    def need(self, ok: bool, code: str) -> None:
        if not ok:
            raise SeedError(code)

    def notice(self, answer: dict, *wanted: str) -> str:
        notice = answer.get("notice", "")
        if notice not in wanted:
            raise SeedError(f"unexpected {notice or answer.get('status')} {answer.get('refused', '')}".strip())
        return notice

    # 1
    def reset(self) -> None:
        tokens = {role: secrets.token_urlsafe(32) for role in ROLES}
        if self.sql.mode == "none":
            for role in ROLES:
                self.faces[role] = self._try_session(role)
            self.say("reset", "skipped (no SQL); sessions from /try")
            return
        self.sql.run("select guildops_v07.showcase_reset()")
        for role, token in tokens.items():
            digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
            self.sql.run(f"select guildops_v07.showcase_seed_session('{role}', decode('{digest}', 'hex'))")
            self.faces[role] = Face(self.base, token)
        folders = "skipped (no GUILDOPS_JOB_URL)"
        if self.job_url and self.job_token:
            req = urllib.request.Request(self.job_url.rstrip("/") + "/showcase/reset", data=b"{}", method="POST",
                                         headers={"X-Job-Token": self.job_token, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as res:
                    folders = f"job server folders={json.loads(res.read() or b'{}').get('folders', '?')}"
            except urllib.error.HTTPError as err:
                raise SeedError(f"job_server_reset_{err.code}") from None
        self.say("reset", "ok", sessions=len(tokens), note=folders.replace(" ", "_"))

    def _try_session(self, role: str) -> Face:
        probe = Face(self.base, "")
        body, ctype = multipart([("role", role)])
        res = probe.request("POST", "/try/enter", data=body, ctype=ctype)
        self.need(res.status == 303, f"try_enter_{res.status}")
        cookie = res.headers.get("set-cookie", "")
        match = re.search(r"go_session=([^;]+)", cookie)
        self.need(bool(match), "try_enter_no_cookie")
        return Face(self.base, urllib.parse.unquote(match.group(1)))

    # 2
    def sheet(self) -> None:
        book = self._workbook()
        op = self.faces["operator"]
        sha = hashlib.sha256(book).hexdigest()
        begin = op.request("POST", f"/g/{GUILD}/intake/upload?step=begin", ctype="application/json",
                           data=json.dumps({"name": "synthetic-zeus-power.xlsx", "size": len(book), "sha256": sha}).encode())
        job_id = ""
        if begin.status == 200 and (begin.json() or {}).get("ok"):
            upload = begin.json()["upload"]
            size = int(upload.get("chunkBytes") or CHUNK)
            for seq in range(int(upload.get("chunkCount") or 1)):
                piece = book[seq * size:(seq + 1) * size]
                res = op.request("POST", f"/g/{GUILD}/intake/upload?step=chunk&upload={upload['id']}&seq={seq}",
                                 data=piece, ctype="application/octet-stream")
                self.need(res.status == 200, f"chunk_{res.status}")
            fin = op.request("POST", f"/g/{GUILD}/intake/upload?step=finish", ctype="application/json",
                             data=json.dumps({"upload": upload["id"]}).encode())
            self.need(fin.status == 202, f"finish_{fin.status}_{(fin.json() or {}).get('code', '')}")
            job_id = fin.json()["job"]["id"]
        else:
            code = (begin.json() or {}).get("code", "")
            self.need(begin.status == 409 and code == "intake_chunks_off", f"begin_{begin.status}_{code}")
            body, ctype = multipart([], [("file", "synthetic-zeus-power.xlsx", book,
                                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
            res = op.request("POST", f"/g/{GUILD}/intake", data=body, ctype=ctype)
            out = res.json() or {}
            self.need(res.status in (200, 202) and out.get("ok"), f"intake_{res.status}_{out.get('code', '')}")
            job_id = (out.get("job") or {}).get("id", "")
        if not job_id:
            self.say("sheet", "parsed in the face (no job server: local stack)", bytes=len(book))
            return
        status = self._wait_job(job_id)
        self.counts["job_status"] = status
        self.say("sheet", status, bytes=len(book))

    def _wait_job(self, job_id: str) -> str:
        deadline = time.monotonic() + self.job_timeout
        last = ""
        while time.monotonic() < deadline:
            res = self.faces["operator"].get(f"/g/{GUILD}/jobs/{job_id}/status")
            out = res.json() or {}
            self.need(res.status == 200, f"job_status_{res.status}")
            last = str(out.get("status", ""))
            if not out.get("unfinished"):
                self.need(last in ("confirmed", "unchanged"), f"job_{last}")
                return last
            time.sleep(self.poll_seconds)
        raise SeedError(f"job_timeout_{last}")

    def _workbook(self) -> bytes:
        folder = Path(tempfile.mkdtemp(prefix="guildops-showcase-", dir=self.workdir))
        path = folder / "synthetic-zeus-power.xlsx"
        res = subprocess.run([sys.executable, str(ROOT / "examples" / "ax-agent" / "workbooks" / "zeus_power.py"),
                              "--out", str(path)], capture_output=True, text=True)
        self.need(res.returncode == 0 and path.is_file(), "workbook_generator_failed")
        return path.read_bytes()

    def _screenshot(self) -> bytes:
        folder = Path(tempfile.mkdtemp(prefix="guildops-showcase-shot-", dir=self.workdir))
        res = subprocess.run([sys.executable, str(ROOT / "examples" / "ax-agent" / "screenshots" / "make_synthetic.py"),
                              str(folder)], capture_output=True, text=True)
        path = folder / "synthetic-power.png"
        self.need(res.returncode == 0 and path.is_file(), "screenshot_generator_failed")
        return path.read_bytes()

    # 3
    def roster(self) -> None:
        op = self.faces["operator"]
        out = op.form(f"/g/{GUILD}/roster", [("action", "approve_sheet_all"), ("tab", "roster")])
        if out.get("notice") != "candidates-approved-all" and "job_status" not in self.counts:
            # A local stack without a job server: no sheet names reach 명단, so synthetic names go in by the manual
            # route (후보 → 승인), the same screens a guild without a sheet uses. Never on the hosted path (a job ran).
            notice = self._manual_roster(op)
        else:
            notice = self.notice(out, "candidates-approved-all", "candidates-none", "candidate-member")
        linked = "skipped (no SQL)"
        if self.sql.mode != "none":
            self.sql.run("select guildops_v07.showcase_link_characters()")
            linked = "ok"
        self.say("roster", notice, link=linked.replace(" ", "_"))

    def _manual_roster(self, op: Face) -> str:
        for n in range(1, 6):
            added = op.form(f"/g/{GUILD}/roster", [("action", "candidate"), ("candidate_name", f"synthetic-show-{n}")])
            self.notice(added, "candidate-added", "candidate-pending", "candidate-member")
        approved = 0
        for path in (f"/g/{GUILD}?area=guild&tab=roster", f"/g/{GUILD}?area=guild&tab=raids"):
            page = op.get(path)
            for form in forms_of(page.text):
                fields = dict(form["fields"])
                if form["action"].endswith(f"/g/{GUILD}/roster") and fields.get("action") == "approve_candidate":
                    done = op.form(f"/g/{GUILD}/roster", [(k, v) for k, v in form["fields"] if k != "role"])
                    self.need(done.get("status") in (200, 303) and not done.get("refused"), "candidate_approve_refused")
                    approved += 1
            if approved:
                break
        self.need(approved >= 2, f"manual_roster_{approved}")
        return f"manual-candidates-approved={approved}"

    # 4
    def ratio(self) -> None:
        op = self.faces["operator"]
        page = op.get(f"/g/{GUILD}?area=guild&tab=ratio")
        self.need(page.status == 200, f"ratio_page_{page.status}")
        form = next((f for f in forms_of(page.text) if f["action"].endswith(f"/g/{GUILD}/ratio")
                     and ("action", "apply") in f["fields"]), None)
        if form is None:
            self.say("ratio", "no ratio form (no sheet ratio read)")
            return
        fields = [(k, v) for k, v in form["fields"] if k != "role"]
        out = op.form(f"/g/{GUILD}/ratio", fields)
        self.notice(out, "ratio-applied")
        state = op.get(f"/g/{GUILD}/ratio?view=state").json() or {}
        self.counts["ratio_version"] = state.get("approved_version")
        self.say("ratio", "ratio-applied", fields=sum(1 for k, _ in fields if k.startswith("pct_")))

    # 5
    def rewards(self) -> None:
        op = self.faces["operator"]
        page = op.get(f"/g/{GUILD}?area=raid")
        self.need(page.status == 200, f"raid_page_{page.status}")
        form = next((f for f in forms_of(page.text) if f["action"].endswith(f"/g/{GUILD}/tonight")), None)
        self.need(form is not None, "reward_form_missing")
        people = [value for name, value, _ in form["checkboxes"] if name == "participant"]
        self.need(len(people) >= 2, "roster_too_small")
        methods = [v for k, v in form["fields"] if k == "split_method"]
        events = []
        # The first reward has everyone (so the linked characters can bid on its auction), the second a few.
        plans = (("합성 보스 A", "30000", "ratio_weights", people),
                 ("합성 보스 B", "12000", "equal_split", people[: min(len(people), 4)]))
        for boss, sale, method, who in plans:
            fields = [("content_kind", "boss"), ("boss_name", boss), ("sale_minor", sale), ("split_method", method),
                      ("once", str(uuid.uuid4()))] + [("participant", p) for p in who]
            out = op.form(f"/g/{GUILD}/tonight", fields)
            if out.get("notice") in ("ratio-missing-power", "ratio-not-approved", "engine-needed", "calc-unresolved"):
                fields = [(k, "equal_split" if k == "split_method" else v) for k, v in fields if k != "once"]
                fields.append(("once", str(uuid.uuid4())))
                out = op.form(f"/g/{GUILD}/tonight", fields)
            self.notice(out, "draft-preview")
            event = query_of(out.get("location", ""), "record_event")
            self.need(bool(event), "record_event_missing")
            confirm = op.form(f"/g/{GUILD}/roster", [("action", "confirm"), ("event_id", event)])
            self.notice(confirm, "roster-confirmed")
            events.append({"event": event, "people": who})
        self.events = events
        self.say("rewards", "draft-preview x2 + roster-confirmed x2", participants=len(plans[0][3]), methods=len(methods))

    # 6
    def approve(self) -> None:
        ap = self.faces["approver"]
        done = 0
        for _ in range(4):
            page = ap.get(f"/g/{GUILD}?area=approve")
            self.need(page.status == 200, f"approve_page_{page.status}")
            form = next((f for f in forms_of(page.text) if f["action"].endswith(f"/g/{GUILD}/approve")), None)
            if form is None:
                break
            run_id = dict(form["fields"]).get("run_id", "")
            out = ap.form(f"/g/{GUILD}/approve", [("run_id", run_id)])
            self.notice(out, "posted")
            done += 1
            if done == 2:
                break
        self.need(done == 2, f"approved_{done}")
        self.say("approve", "posted x2")

    # 7
    def auction(self) -> None:
        op = self.faces["operator"]
        first = self.events[0]
        opened = op.form(f"/g/{GUILD}/auctions", [("action", "open"), ("event_id", first["event"]), ("item", "합성 스킬북"),
                                                  ("category", "스킬류"), ("qty", "1"), ("start_minor", "50")])
        self.notice(opened, "auction-opened")
        page = op.get(f"/g/{GUILD}?area=bid")
        ids = re.findall(r'id="auction-([0-9a-f-]{36})"', page.text) or re.findall(r'name="auction_id" value="([^"]+)"', page.text)
        self.need(bool(ids), "auction_id_missing")
        auction_id = ids[0]
        bidders = self._owned_attendees(first["people"])
        placed = 0
        for index, character in enumerate(bidders[:2]):
            out = op.form(f"/g/{GUILD}/bids", [("action", "place"), ("auction_id", auction_id), ("character_id", character),
                                               ("min_minor", str(60 + index * 20)), ("max_minor", str(90 + index * 40))])
            self.notice(out, "bid-placed")
            placed += 1
        self.need(placed == 2, f"bids_{placed}")
        closed = op.form(f"/g/{GUILD}/auctions", [("action", "close"), ("auction_id", auction_id)])
        self.notice(closed, "auction-closed")
        live = op.get(f"/g/{GUILD}/auctions/{auction_id}/live").json() or {}
        self.counts["auction_status"] = (live.get("auction") or live).get("status")
        self.say("auction", "auction-closed", bids=placed)

    def _owned_attendees(self, people: list[str]) -> list[str]:
        """Bids need an owned character present on the event (019): the linked characters 명단 › 구성원 연결 lists
        (data-linked-character, SQL showcase_link_characters). Without SQL (dry run) the reward's first two."""
        page = self.faces["operator"].get(f"/g/{GUILD}?area=guild&tab=roster")
        linked = re.findall(r'data-linked-character="([^"]+)"', page.text)
        owned = [p for p in people if p in linked]
        return owned if len(owned) >= 2 else people[:2]

    # 8
    def screenshot(self) -> None:
        image = self._screenshot()
        body, ctype = multipart([("kind_hint", "combat_power")], [("image", "synthetic-power.png", image, "image/png")])
        res = self.faces["operator"].request("POST", f"/g/{GUILD}/screenshot?format=json", data=body, ctype=ctype,
                                             headers={"Accept": "application/json"}, timeout=180)
        out = res.json() or {}
        self.need(res.status == 200 and out.get("ok") is not False, f"screenshot_{res.status}")
        self.say("screenshot", str(out.get("kind") or "read"), rows=len(out.get("rows") or []))

    # 9
    def operator_ai(self) -> None:
        op = self.faces["operator"]
        res = op.request("POST", f"/g/{GUILD}/operator-chat/api", data=json.dumps({"kind": "sheet"}).encode(),
                         ctype="application/json")
        conv = (res.json() or {}).get("conversation", {}).get("id", "")
        self.need(res.status in (200, 201) and bool(conv), f"chat_new_{res.status}")
        answered = 0
        for question in QUESTIONS:
            body, ctype = multipart([("action", "message"), ("text", question)])
            turn = op.request("POST", f"/g/{GUILD}/operator-chat/api/{conv}/turn", data=body, ctype=ctype, timeout=240)
            self.need(turn.status == 200, f"chat_turn_{turn.status}_{(turn.json() or {}).get('error', '') if turn.body[:1] == b'{' else ''}")
            events = re.findall(r"^event: (\w+)", turn.text, re.M)
            self.need("end" in events and "error" not in events, "chat_turn_error")
            answered += 1
        self.say("operator AI", "answered", questions=answered)

    # 10
    def caps(self) -> None:
        if self.sql.mode == "none":
            self.say("caps", "skipped (no SQL)")
            return
        self.sql.run("select guildops_v07.showcase_usage_clear()")
        self.say("caps", "cleared")

    def member_view(self) -> None:
        res = self.faces["member"].get(f"/g/{GUILD}")
        self.need(res.status == 200, f"member_home_{res.status}")
        self.need('id="showcase-banner"' in res.text, "member_home_no_banner")
        self.say("member 내 현황", "200 with the showcase banner")

    def pending_runs(self) -> list[str]:
        """The approver's 할 일 (?area=approve): run ids of the drafts waiting for approval (one approve form each)."""
        page = self.faces["approver"].get(f"/g/{GUILD}?area=approve")
        self.need(page.status == 200, f"approve_page_{page.status}")
        ids = []
        for form in forms_of(page.text):
            if form["action"].endswith(f"/g/{GUILD}/approve"):
                run_id = dict(form["fields"]).get("run_id", "")
                if run_id and run_id not in ids:
                    ids.append(run_id)
        return ids

    # 12
    def pending_draft(self) -> None:
        before = len(self.pending_runs())
        if before == 0:
            op = self.faces["operator"]
            page = op.get(f"/g/{GUILD}?area=raid")
            self.need(page.status == 200, f"raid_page_{page.status}")
            form = next((f for f in forms_of(page.text) if f["action"].endswith(f"/g/{GUILD}/tonight")), None)
            self.need(form is not None, "reward_form_missing")
            people = [value for name, value, _ in form["checkboxes"] if name == "participant"]
            who = people[: min(len(people), 3)]
            self.need(len(who) >= 1, "roster_too_small")
            fields = [("content_kind", "boss"), ("boss_name", PENDING_BOSS), ("sale_minor", "9000"),
                      ("split_method", "equal_split"), ("once", str(uuid.uuid4()))] + [("participant", p) for p in who]
            out = op.form(f"/g/{GUILD}/tonight", fields)
            self.notice(out, "draft-preview")
            event = query_of(out.get("location", ""), "record_event")
            self.need(bool(event), "record_event_missing")
            confirm = op.form(f"/g/{GUILD}/roster", [("action", "confirm"), ("event_id", event)])
            self.notice(confirm, "roster-confirmed")
            status = "draft-preview + roster-confirmed (left for the approver)"
        else:
            status = "already pending"
        after = len(self.pending_runs())
        self.need(after == 1, f"pending_drafts_{after}")
        self.counts["pending"] = after
        self.say("pending draft", status, pending=after)

    def run(self) -> int:
        for step in (self.reset, self.sheet, self.roster, self.ratio, self.rewards, self.approve, self.auction,
                     self.screenshot, self.operator_ai, self.caps, self.member_view, self.pending_draft):
            step()
        self.out(f"done: steps={len(self.steps)} job={self.counts.get('job_status', '-')} "
                 f"ratio_version={self.counts.get('ratio_version', '-')} auction={self.counts.get('auction_status', '-')} "
                 f"pending={self.counts.get('pending', '-')}")
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base_url", help="the face, e.g. https://guildops-gray.vercel.app")
    ap.add_argument("--dsn", default="", help="a localhost Postgres instead of the linked ax-guildops (local stack only)")
    ap.add_argument("--dry-run", action="store_true", help="local stack only: no SQL unless --dsn, sessions from /try")
    ap.add_argument("--poll", type=float, default=5.0, help="seconds between job status reads")
    args = ap.parse_args(argv)

    host = urllib.parse.urlparse(args.base_url).hostname or ""
    if args.dry_run and host not in LOCAL_HOSTS:
        print("--dry-run runs against a local stack only (127.0.0.1 / localhost)", file=sys.stderr)
        return 2
    if args.dsn and not _local_dsn(args.dsn):
        print("--dsn must be a localhost postgres:// URL (production uses the linked project)", file=sys.stderr)
        return 2
    mode = "dsn" if args.dsn else ("none" if args.dry_run else "supabase")
    seed = Seed(base=args.base_url, sql=Sql(mode, args.dsn), poll_seconds=args.poll, dry_run=args.dry_run,
                job_url=os.environ.get("GUILDOPS_JOB_URL", ""), job_token=os.environ.get("GUILDOPS_JOB_TOKEN", ""))
    try:
        return seed.run()
    except SeedError as err:
        print(f"stopped at step {len(seed.steps) + 1}: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
