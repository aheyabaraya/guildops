"""Web upload -> job queue through the shipped Next face on the Postgres backend (plan 23).

Runs only against a throwaway LOCAL Postgres with 001-044 where the role guildops_app may log in (local only):
  GUILDOPS_V07_LIVE=1 GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:<port>/guildops \
    python3 -m unittest product.service.test_face_upload_queue
A fake job server on 127.0.0.1 stands in for the work server and records the wake calls. Synthetic seed users (003)
and a synthetic ExcelJS workbook only.
Bad cases that must fail: no session (401, even with a broken body), a member, another guild's operator, an oversize or
non-zip file, a second upload while a job is active, and a wake that fails (the job must stay queued).
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from product.service.store import local_dsn
from product.service.test_face_intake import _xlsx_intake
from product.service.test_next_face import BIN, FACE, ROOT, _free_port

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
DSN = local_dsn() if LIVE else None
if not DSN or shutil.which("psql") is None:
    raise unittest.SkipTest("needs GUILDOPS_V07_LIVE=1, a localhost GUILDOPS_V07_LOCAL_DSN with 001-044, and psql")
APP_DSN = "postgres://guildops_app@" + DSN.split("@", 1)[1]

USERS = {
    "zeus_operator": "cccccccc-0001-4000-8000-000000000001",
    "zeus_approver": "cccccccc-0001-4000-8000-000000000002",
    "zeus_member": "cccccccc-0001-4000-8000-000000000003",
    "lords_operator": "cccccccc-0001-4000-8000-000000000004",
}
TOKEN = "synthetic-job-token"
MAX_UPLOAD = 10 * 1024 * 1024
MIB = 1024 * 1024


def sql(text: str) -> str:
    done = subprocess.run(["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", DSN, "-f", "-"],
                          input=text, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return done.stdout.strip()


class FakeJobServer(BaseHTTPRequestHandler):
    mode = "ok"  # ok -> 200, fail -> 500, slow -> no answer before the face's timeout
    calls: list[tuple[str, str]] = []

    def do_POST(self):  # noqa: N802
        FakeJobServer.calls.append((self.path, self.headers.get("x-job-token", "")))
        if FakeJobServer.mode == "slow":
            time.sleep(4)
        status = 500 if FakeJobServer.mode == "fail" else 200
        body = json.dumps({"ok": status == 200, "requeued": 0, "expired": 0, "ran": []}).encode()
        try:
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *_args):
        pass


class UploadQueueFaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = ThreadingHTTPServer(("127.0.0.1", 0), FakeJobServer)
        threading.Thread(target=cls.jobs.serve_forever, daemon=True).start()
        cls.port = _free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.tokens = {name: secrets.token_urlsafe(24) for name in USERS}
        rows = ",".join(
            f"('{USERS[name]}'::uuid, decode('{hashlib.sha256(tok.encode()).hexdigest()}', 'hex'), 'invite', now() + interval '1 day')"
            for name, tok in cls.tokens.items()
        )
        sql(f"insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at) values {rows}; select 1;")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.book = Path(cls.tmp.name) / "synthetic-guild.xlsx"
        _xlsx_intake(cls.book)
        env = os.environ.copy()
        env.pop("GUILDOPS_FACE_BACKEND", None)
        env.update({
            "NEXT_TELEMETRY_DISABLED": "1", "GUILDOPS_FACE_PORT": str(cls.port), "GUILDOPS_FACE_LIVE": "0",
            "GUILDOPS_FACE_DEV_ROLE": "0", "GUILDOPS_DATABASE_URL": APP_DSN, "GUILDOPS_SCREENSHOT_BACKEND": "fake",
            "GUILDOPS_JOB_URL": f"http://127.0.0.1:{cls.jobs.server_address[1]}", "GUILDOPS_JOB_TOKEN": TOKEN,
            "GUILDOPS_JOB_RUNNER": "local",  # the server this face wakes (044): every upload is queued for it
        })
        if os.environ.get("GUILDOPS_FACE_SKIP_BUILD") != "1":
            subprocess.check_call(["npm", "run", "build"], cwd=FACE, env=env, stdout=subprocess.DEVNULL)
        cls.log = open(Path(cls.tmp.name) / "face.log", "w", encoding="utf-8")
        cls.proc = subprocess.Popen([str(BIN), "start"], cwd=ROOT, env=env, stdout=cls.log, stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(80):
            try:
                with urllib.request.urlopen(cls.base + "/health", timeout=0.5):
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(0.25)

    @classmethod
    def tearDownClass(cls):
        if cls.proc.poll() is None:
            os.killpg(cls.proc.pid, signal.SIGTERM)
            cls.proc.wait(timeout=10)
        cls.log.close()
        cls.jobs.shutdown()
        ids = ",".join(f"'{uid}'::uuid" for uid in USERS.values())
        sql(f"delete from guildops_v07.sessions where user_id in ({ids}) and provider = 'invite' and expires_at < now() + interval '2 days'; select 1;")
        cls.clean()
        cls.tmp.cleanup()

    @staticmethod
    def clean():
        guilds = "(select id from guildops_v07.guilds where slug in ('g-zeus', 'g-lords'))"
        sql(f"delete from guildops_v07.ingest_issues where guild_id in {guilds};"
            f"delete from guildops_v07.ingest_jobs where guild_id in {guilds} and rerun_of is not null;"
            f"delete from guildops_v07.ingest_jobs where guild_id in {guilds};"
            f"delete from guildops_v07.ingest_files where guild_id in {guilds};"
            f"delete from guildops_v07.ingest_uploads where guild_id in {guilds}; select 1;")

    def setUp(self):
        self.clean()
        FakeJobServer.mode = "ok"
        FakeJobServer.calls.clear()

    # --- helpers -----------------------------------------------------------------------------------------------
    def request(self, path: str, *, user: str | None = None, data: bytes | None = None, headers: dict | None = None):
        head = {"Origin": self.base, "Referer": self.base + path, **(headers or {})}
        if user:
            head["Cookie"] = f"go_session={self.tokens[user]}"
        req = urllib.request.Request(self.base + path, data=data, headers=head, method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            body = err.read().decode()
            err.close()
            return err.code, body

    def upload(self, user: str | None, data: bytes | None = None, name: str = "synthetic-guild.xlsx", guild: str = "g-zeus"):
        boundary = "----GuildOpsUploadQueue"
        payload = data if data is not None else self.book.read_bytes()
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                "Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n").encode() + payload + f"\r\n--{boundary}--\r\n".encode()
        return self.request(f"/g/{guild}/intake", user=user, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})

    def counts(self, guild: str = "g-zeus") -> tuple[int, int]:
        out = sql(f"select (select count(*) from guildops_v07.ingest_files where guild_id = guildops_v07.guild_uuid('{guild}')) || '|' || "
                  f"(select count(*) from guildops_v07.ingest_jobs where guild_id = guildops_v07.guild_uuid('{guild}'));")
        files, jobs = out.split("|")
        return int(files), int(jobs)

    def job_status(self, job_id: str) -> str:
        return sql(f"select status from guildops_v07.ingest_jobs where id = '{job_id}'::uuid;")

    def wake_calls(self) -> int:
        return sum(1 for path, token in FakeJobServer.calls if path == "/jobs/wake" and token == TOKEN)

    # --- tests -------------------------------------------------------------------------------------------------
    def test_operator_upload_queues_one_job_and_a_file_and_wakes_once(self):
        code, body = self.upload("zeus_operator")
        self.assertEqual(code, 202, body)
        answer = json.loads(body)
        self.assertEqual((answer["queued"], answer["job"]["status"], answer["wake"]), (True, "queued", "sent"))
        self.assertNotIn("preview", answer)  # the old in-Node parse did not run
        self.assertEqual(self.counts(), (1, 1))
        self.assertEqual(self.job_status(answer["job"]["id"]), "queued")
        ref = sql(f"select workbook_ref = 'ingest_files:' || (select id::text from guildops_v07.ingest_files where guild_id = guildops_v07.guild_uuid('g-zeus')) "
                  f"from guildops_v07.ingest_jobs where id = '{answer['job']['id']}'::uuid;")
        self.assertEqual(ref, "t")
        # 044: the job is for the server this face wakes; the other runner's claim does not take it
        self.assertEqual(sql(f"select coalesce(runner, '-') from guildops_v07.ingest_jobs where id = '{answer['job']['id']}'::uuid;"), "local")
        self.assertEqual(sql("select count(*) from guildops_v07.ingest_claim_job('test-worker', 'modal');"), "0")
        self.assertEqual(self.job_status(answer["job"]["id"]), "queued")
        self.assertEqual(self.wake_calls(), 1)
        self.assertNotIn(TOKEN, body)

    def test_approver_upload_is_403_and_stores_nothing(self):
        # D100 (min 2026-12-02 "승인자라는 건 제외합니다"): only the operator puts sheets in (face route and SQL 063)
        code, _ = self.upload("zeus_approver")
        self.assertEqual(code, 403)
        self.assertEqual(self.counts(), (0, 0))
        self.assertEqual(self.wake_calls(), 0)

    def test_member_upload_is_403_and_stores_nothing(self):
        code, _ = self.upload("zeus_member")
        self.assertEqual(code, 403)
        self.assertEqual(self.counts(), (0, 0))
        self.assertEqual(self.wake_calls(), 0)

    def test_other_guild_operator_is_403_and_stores_nothing(self):
        code, _ = self.upload("lords_operator", guild="g-zeus")
        self.assertEqual(code, 403)
        self.assertEqual(self.counts(), (0, 0))

    def test_no_session_is_401_even_with_a_broken_body(self):
        code, _ = self.upload(None)
        self.assertEqual(code, 401)
        code, _ = self.request("/g/g-zeus/intake", data=b"not a form", headers={"Content-Type": "multipart/form-data; boundary=x"})
        self.assertEqual(code, 401)
        self.assertEqual(self.counts(), (0, 0))

    def test_oversize_and_non_zip_are_refused_and_store_nothing(self):
        code, body = self.upload("zeus_operator", data=b"PK\x03\x04" + b"0" * MAX_UPLOAD)
        self.assertEqual(code, 400, body)
        self.assertIn("intake_file_rejected", body)
        code, body = self.upload("zeus_operator", data=b"not a zip at all")
        self.assertEqual(code, 400, body)
        self.assertEqual(self.counts(), (0, 0))
        self.assertEqual(self.wake_calls(), 0)

    def test_second_upload_while_active_is_409(self):
        self.assertEqual(self.upload("zeus_operator")[0], 202)
        code, body = self.upload("zeus_operator")
        self.assertEqual(code, 409, body)
        self.assertIn("intake_job_active", body)
        self.assertEqual(self.counts(), (1, 1))

    def test_wake_failure_keeps_the_job_queued(self):
        FakeJobServer.mode = "fail"
        code, body = self.upload("zeus_operator")
        self.assertEqual(code, 202, body)
        answer = json.loads(body)
        self.assertEqual(answer["wake"], "failed")
        self.assertEqual(self.job_status(answer["job"]["id"]), "queued")
        self.clean()
        FakeJobServer.mode = "slow"
        code, body = self.upload("zeus_operator")
        answer = json.loads(body)
        self.assertEqual((code, answer["wake"]), (202, "pending"))
        self.assertEqual(self.job_status(answer["job"]["id"]), "queued")

    def test_panel_reads_the_jobs_status_step_and_issues(self):
        job_id = json.loads(self.upload("zeus_operator")[1])["job"]["id"]
        FakeJobServer.calls.clear()
        code, page = self.request("/g/g-zeus?area=intake", user="zeus_operator")
        self.assertEqual(code, 200)
        self.assertIn('id="jobs-panel"', page)
        self.assertIn("대기 중", page)
        self.assertIn("작업 서버: 보낸 곳 local · 돌린 곳 아직 없음", page)
        for _ in range(40):  # the unfinished job gets one wake after the page is sent
            if self.wake_calls():
                break
            time.sleep(0.1)
        self.assertEqual(self.wake_calls(), 1)
        sql("select * from guildops_v07.ingest_claim_job('test-worker', 'local'); "
            f"select guildops_v07.ingest_job_step('{job_id}'::uuid, 'classify');")
        page = self.request("/g/g-zeus?area=intake", user="zeus_operator")[1]
        self.assertIn("분석 중", page)
        self.assertIn("지금 단계: classify", page)
        issues = [{"kind": "classification_failed", "node": "classify", "severity": "block", "guild_apply": "pending", "retry": False,
                   "message": "m", "code": "model_timeout", "tab_index": 2, "cells": ["A1"], "count": 1}]
        sql(f"select guildops_v07.ingest_job_finish('{job_id}'::uuid, 'needs_review', 'run-1', '', '', "
            f"'{json.dumps({'strict_pass': True, 'verify_pass': False, 'ran_on': 'local'})}'::jsonb, '{json.dumps(issues)}'::jsonb);")
        page = self.request("/g/g-zeus?area=intake", user="zeus_operator")[1]
        self.assertIn("검토 대기", page)
        self.assertIn("작업 서버: 보낸 곳 local · 돌린 곳 local", page)
        self.assertIn('data-kind="classification_failed"', page)
        self.assertIn(f"/g/g-zeus/jobs/{job_id}/rerun", page)
        # the same job with only a wrong-cell issue: no rerun button (stream A contract)
        wrong = [dict(issues[0], kind="wrong_cell", node="verify", guild_apply="tab_view_only")]
        sql(f"update guildops_v07.ingest_jobs set status = 'running' where id = '{job_id}'::uuid; "
            f"select guildops_v07.ingest_job_finish('{job_id}'::uuid, 'needs_review', 'run-2', '', '', '{{}}'::jsonb, '{json.dumps(wrong)}'::jsonb);")
        page = self.request("/g/g-zeus?area=intake", user="zeus_operator")[1]
        self.assertIn('data-kind="wrong_cell"', page)
        self.assertNotIn(f"/g/g-zeus/jobs/{job_id}/rerun", page)
        # members never see the panel
        page = self.request("/g/g-zeus?area=intake", user="zeus_member")[1]
        self.assertNotIn('id="jobs-panel"', page)

    def test_panel_shows_the_stored_guide_and_an_action_for_every_open_item(self):
        # The 2026-11-30 walkthrough: a confirmed job with a changed tab showed "운영 안내는 아직 없어요" and no button.
        job_id = json.loads(self.upload("zeus_operator")[1])["job"]["id"]
        guide = {"status": "confirmed", "headline": "합성 확정 안내", "next_steps": ["합성 다음 하나", "합성 다음 둘"],
                 "issues": [{"kind": "reupload_changed_tab", "tab_index": 1, "tab_name": "합성분배", "label": "참고",
                             "fix_prompt": "‘합성분배’ 탭의 구조가 지난번과 달라졌어요. 무엇이 바뀌었는지 보여 주세요."}]}
        summary = {"strict_pass": True, "verify_pass": True, "guide": guide,
                   "decisions": {"proposed": {"keep": 2}, "review_changes": 2, "confirmed": {"combine": 2}}}
        changed = [{"kind": "reupload_changed_tab", "node": "human_packet", "severity": "info", "guild_apply": "pending", "retry": False,
                    "message": "m", "code": "", "tab_index": 1, "cells": [], "count": 1}]
        sql("select * from guildops_v07.ingest_claim_job('test-worker', 'local'); "
            f"select guildops_v07.ingest_job_finish('{job_id}'::uuid, 'confirmed', 'run-1', '', 'h', "
            f"'{json.dumps(summary, ensure_ascii=False)}'::jsonb, '{json.dumps(changed)}'::jsonb);")
        page = self.request("/g/g-zeus?area=intake", user="zeus_operator")[1]
        self.assertIn("합성 확정 안내", page)
        self.assertIn("합성 다음 하나", page)
        self.assertIn("합성 다음 둘", page)
        self.assertNotIn("운영 안내는 아직 없어요", page)
        self.assertIn('data-kind="reupload_changed_tab" data-open="0"', page)
        self.assertIn("검토를 마치고 확정에 넣었어요", page)
        self.assertIn("‘합성분배’ 탭", page)
        self.assertIn("area=guild&amp;tab=source", page)
        self.assertIn("자동 제안: 그대로 2 → 검토에서 바꾼 항목 2개 → 확정본: 기능에 묶음 2", page)
        # needs review, unresolved tab, no stored guide: the item is open and has an action; the panel says the guide is missing
        open_rows = [{"kind": "unresolved_item", "node": "human_packet", "severity": "block", "guild_apply": "pending", "retry": False,
                      "message": "m", "code": "", "tab_index": 2, "cells": [], "count": 1}]
        sql(f"update guildops_v07.ingest_jobs set status = 'running' where id = '{job_id}'::uuid; "
            f"select guildops_v07.ingest_job_finish('{job_id}'::uuid, 'needs_review', 'run-2', '', '', '{{}}'::jsonb, '{json.dumps(open_rows)}'::jsonb);")
        page = self.request("/g/g-zeus?area=intake", user="zeus_operator")[1]
        self.assertIn('data-kind="unresolved_item" data-open="1"', page)
        self.assertIn("처리할 것 1개", page)
        self.assertIn("원본 보기에서 탭 열기", page)
        self.assertIn("운영 안내가 저장되지 않았어요", page)


    # --- H3: the job list (run 5, shot 91) and the submit lock's answer (shot 113) --------------------------------
    def finish(self, job_id: str, status: str, summary: dict, issues: list, runner: str = "local") -> None:
        sql(f"select * from guildops_v07.ingest_claim_job('test-worker', '{runner}'); "
            f"select guildops_v07.ingest_job_finish('{job_id}'::uuid, '{status}', 'run-h3', '', 'h', "
            f"'{json.dumps(summary, ensure_ascii=False)}'::jsonb, '{json.dumps(issues)}'::jsonb);")

    def test_job_list_is_this_guilds_newest_first_and_opens_an_older_job(self):
        older = json.loads(self.upload("zeus_operator")[1])["job"]["id"]
        self.finish(older, "confirmed", {"ran_on": "local", "guide": {"headline": "합성 첫 작업 안내", "next_steps": []}}, [])
        newer = json.loads(self.upload("zeus_operator")[1])["job"]["id"]
        open_rows = [{"kind": "unresolved_item", "node": "human_packet", "severity": "block", "guild_apply": "pending", "retry": False,
                      "message": "m", "code": "", "tab_index": 2, "cells": [], "count": 1}]
        self.finish(newer, "needs_review", {"ran_on": "local", "guide": {"headline": "합성 둘째 작업 안내", "next_steps": []}}, open_rows)
        sql(f"update guildops_v07.ingest_jobs set created_at = now() - interval '1 hour' where id = '{older}'::uuid;")
        lords = json.loads(self.upload("lords_operator", guild="g-lords")[1])["job"]["id"]
        self.finish(lords, "confirmed", {"guide": {"headline": "다른 길드 비밀 안내", "next_steps": []}}, [])

        code, page = self.request("/g/g-zeus?area=intake", user="zeus_operator")
        self.assertEqual(code, 200)
        self.assertIn('id="jobs-list"', page)
        self.assertLess(page.index(f'data-job="{newer}"'), page.index(f'data-job="{older}"'), "newest first")
        self.assertIn("최근 작업 2개", page)
        self.assertNotIn(lords, page, "another guild's job must never be listed")
        self.assertNotIn("다른 길드 비밀 안내", page)
        self.assertIn(f'id="jobs-selected" data-job="{newer}"', page)
        self.assertIn("합성 둘째 작업 안내", page)
        self.assertIn('data-kind="unresolved_item" data-open="1"', page)
        self.assertIn(f"area=intake&amp;job={older}", page)

        page = self.request(f"/g/g-zeus?area=intake&job={older}", user="zeus_operator")[1]
        self.assertIn(f'id="jobs-selected" data-job="{older}"', page)
        self.assertIn("합성 첫 작업 안내", page)
        self.assertNotIn("합성 둘째 작업 안내", page)
        self.assertIn("<details class=\"ui-fold jobs-fold\" open=\"\"", page, "a picked job opens the fold")

        # another guild's job id in the address: not shown, the newest job of this guild is, with a note
        page = self.request(f"/g/g-zeus?area=intake&job={lords}", user="zeus_operator")[1]
        self.assertNotIn("다른 길드 비밀 안내", page)
        self.assertIn('id="jobs-missing"', page)
        self.assertIn(f'id="jobs-selected" data-job="{newer}"', page)
        page = self.request("/g/g-zeus?area=intake&job=../../etc", user="zeus_operator")[1]
        self.assertIn(f'id="jobs-selected" data-job="{newer}"', page)
        self.assertNotIn('id="jobs-missing"', page)

        # staff of both guilds: RLS lets this user read g-lords jobs too, so only the guild filter keeps them out
        sql(f"insert into guildops_v07.memberships (user_id, guild_id, role) values ('{USERS['zeus_operator']}'::uuid, "
            "guildops_v07.guild_uuid('g-lords'), 'operator') on conflict do nothing; select 1;")
        try:
            page = self.request("/g/g-zeus?area=intake", user="zeus_operator")[1]
            self.assertNotIn(lords, page, "a job of another guild the same person runs must not be listed here")
            self.assertIn("최근 작업 2개", page)
            page = self.request(f"/g/g-zeus?area=intake&job={lords}", user="zeus_operator")[1]
            self.assertNotIn("다른 길드 비밀 안내", page)
            self.assertIn('id="jobs-missing"', page)
        finally:
            sql(f"delete from guildops_v07.memberships where user_id = '{USERS['zeus_operator']}'::uuid "
                "and guild_id = guildops_v07.guild_uuid('g-lords'); select 1;")
        # the other guild's operator cannot open this guild's intake at all (the face has no g-lords page yet)
        code, page = self.request(f"/g/g-zeus?area=intake&job={older}", user="lords_operator")
        self.assertNotIn("합성 첫 작업 안내", page)
        self.assertNotIn('id="jobs-list"', page)
        # members never see it
        page = self.request(f"/g/g-zeus?area=intake&job={older}", user="zeus_member")[1]
        self.assertNotIn('id="jobs-list"', page)
        self.assertNotIn("합성 첫 작업 안내", page)

    def test_the_lock_fetch_gets_the_result_path_and_notice_and_a_plain_form_the_303(self):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        body = urllib.parse.urlencode({"action": "request", "role": "member", "amount_minor": "999999999", "period": "7d"}).encode()
        def post(extra: dict):
            req = urllib.request.Request(self.base + "/g/g-zeus/withdrawals", data=body, method="POST", headers={
                "Origin": self.base, "Referer": self.base + "/g/g-zeus", "Cookie": f"go_session={self.tokens['zeus_member']}",
                "Content-Type": "application/x-www-form-urlencoded", **extra})
            try:
                with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as res:
                    return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read().decode()
            except urllib.error.HTTPError as err:
                out = (err.code, {k.lower(): v for k, v in err.headers.items()}, err.read().decode())
                err.close()
                return out

        code, headers, text = post({"x-guildops-submit": "1"})
        self.assertEqual(code, 200, text)
        answer = json.loads(text)
        self.assertTrue(answer["location"].startswith("/g/g-zeus?"), answer)
        self.assertIn("notice=insufficient-balance", answer["location"])
        self.assertEqual(headers.get("x-guildops-location"), answer["location"])
        self.assertTrue(answer["notice"], "the lock shows this sentence before the result page arrives")
        code, headers, _ = post({})
        self.assertEqual(code, 303)
        self.assertIn("notice=insufficient-balance", headers.get("location", ""))

    # --- 052: the panel's chunked upload (real-sheet test 2026-12-01) ------------------------------------------------
    def synthetic_book(self, size: int) -> bytes:
        path = Path(self.tmp.name) / f"synthetic-{size}.xlsx"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as book:
            book.writestr("[Content_Types].xml", "<Types/>")
            for i in range(0, size, 2 * MIB):
                book.writestr(f"xl/media/synthetic{i}.bin", secrets.token_bytes(min(2 * MIB, size - i)))
        return path.read_bytes()

    def step(self, user, guild: str, step: str, body: bytes, extra: str = "", kind: str = "application/json"):
        return self.request(f"/g/{guild}/intake/upload?step={step}{extra}", user=user, data=body, headers={"Content-Type": kind})

    def chunked(self, user, data: bytes, guild: str = "g-zeus", skip: int = -1):
        meta = json.dumps({"name": "synthetic-guild.xlsx", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}).encode()
        code, body = self.step(user, guild, "begin", meta)
        if code != 200:
            return code, body
        upload = json.loads(body)["upload"]
        size = upload["chunkBytes"]
        for seq in range(upload["chunkCount"]):
            if seq == skip:
                continue
            code, body = self.step(user, guild, "chunk", data[seq * size:(seq + 1) * size], f"&upload={upload['id']}&seq={seq}", "application/octet-stream")
            if code != 200:
                return code, body
        return self.step(user, guild, "finish", json.dumps({"upload": upload["id"]}).encode())

    def test_chunked_8_mb_upload_is_queued_and_stored_byte_for_byte(self):
        data = self.synthetic_book(8 * MIB)
        started = time.monotonic()
        code, body = self.chunked("zeus_operator", data)
        seconds = time.monotonic() - started
        self.assertEqual(code, 202, body)
        answer = json.loads(body)
        self.assertEqual((answer["queued"], answer["job"]["status"], answer["wake"]), (True, "queued", "sent"))
        self.assertEqual(self.counts(), (1, 1))
        stored = sql("select f.sha256 || '|' || f.size_bytes || '|' || coalesce(j.runner, '-') from guildops_v07.ingest_jobs j "
                     "join guildops_v07.ingest_files f on j.workbook_ref = 'ingest_files:' || f.id::text "
                     f"where j.id = '{answer['job']['id']}'::uuid;")
        self.assertEqual(stored, f"{hashlib.sha256(data).hexdigest()}|{len(data)}|local")
        self.assertEqual(sql("select count(*) from guildops_v07.ingest_uploads;"), "0", "the staged pieces are gone")
        self.assertEqual(self.wake_calls(), 1)
        self.assertLess(seconds, 30, "an 8 MB upload through the local face takes seconds, not minutes")

    def test_chunked_two_guilds_at_once_are_both_queued(self):
        books = {"g-zeus": ("zeus_operator", self.synthetic_book(3 * MIB)), "g-lords": ("lords_operator", self.synthetic_book(3 * MIB))}
        out: dict = {}
        threads = [threading.Thread(target=lambda g=g, u=u, d=d: out.__setitem__(g, self.chunked(u, d, guild=g))) for g, (u, d) in books.items()]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=120)
        for guild in books:
            self.assertEqual(out[guild][0], 202, out[guild][1])
            self.assertEqual(self.counts(guild), (1, 1))

    def test_chunked_upload_refuses_a_member_no_session_a_missing_piece_and_an_oversize_piece(self):
        data = self.synthetic_book(2 * MIB + 100)
        self.assertEqual(self.chunked("zeus_member", data)[0], 403)
        self.assertEqual(self.chunked("lords_operator", data)[0], 403)
        self.assertEqual(self.chunked(None, data)[0], 401)
        code, body = self.chunked("zeus_operator", data, skip=1)
        self.assertEqual(code, 409, body)
        self.assertIn("intake_upload_incomplete", body)
        meta = json.dumps({"name": "synthetic-guild.xlsx", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}).encode()
        upload = json.loads(self.step("zeus_operator", "g-zeus", "begin", meta)[1])["upload"]["id"]
        code, body = self.step("zeus_operator", "g-zeus", "chunk", b"x" * (MIB + 1), f"&upload={upload}&seq=0", "application/octet-stream")
        self.assertEqual(code, 400, body)
        meta = json.dumps({"name": "synthetic-guild.csv", "size": 10, "sha256": "0" * 64}).encode()
        self.assertEqual(self.step("zeus_operator", "g-zeus", "begin", meta)[0], 400)
        self.assertEqual(self.counts(), (0, 0))
        self.assertEqual(self.wake_calls(), 0)


if __name__ == "__main__":
    unittest.main()
