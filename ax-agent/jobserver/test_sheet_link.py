"""POST /intake/sheet-link (D108, min 2026-12-03; SQL 068): 시트 넣기 by Google Sheets link.

Bad cases that must fail: a link that is not a Google Sheets link (another host, http, a look-alike host, userinfo, a
port, a short or missing id, a published `/d/e/` link) reaching the fetch or the database; a redirect to another host
being followed; a private sheet (sign-in redirect, 401/403, an HTML page) passing as a workbook; a file over the cap or
not a zip being stored; a call without the job token; an approver or member (refused by the 068 SQL) getting a fetch;
the link or the sheet id in the job log; the same content twice queueing a second job; a second Google export of the same cells with
shuffled sharedStrings queueing a second job; 다시 가져오기 fetching anything but the kept link.

The fetch is always a fake (`get`); the real Google is never called. `FakeStore` does what the 068 functions do with
the 052 rules (operator only, pieces joined and hashed, the same content as the newest finished job -> unchanged).
`PostgresTest` runs the real 068 SQL on a throwaway LOCAL Postgres with 001-068 applied:
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54329/guildops .venv/bin/python -m unittest jobserver.test_sheet_link
Synthetic workbooks only.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(HERE.parent), str(ROOT)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from fastapi.testclient import TestClient  # noqa: E402

from jobserver import joblog  # noqa: E402
from jobserver import sheet_link as sl  # noqa: E402
from jobserver.app import create_app  # noqa: E402
from jobserver.pgstore import DbError  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.test_xlsx_normalize import shuffled_pair  # noqa: E402
from jobserver.worker import Settings  # noqa: E402

TOKEN = "synthetic-test-token"
OPERATOR = "aaaaaaaa-0068-4000-8000-000000000001"
APPROVER = "aaaaaaaa-0068-4000-8000-000000000002"
MEMBER = "aaaaaaaa-0068-4000-8000-000000000003"
SHEET = "1SyntheticSheetId_abcdefghij-0123456789"
LINK = f"https://docs.google.com/spreadsheets/d/{SHEET}/edit?gid=0#gid=0"


def workbook(text: str = "synthetic") -> bytes:
    """A small real zip with an xlsx-shaped entry list (synthetic values only)."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("[Content_Types].xml", "<Types/>")
        book.writestr("xl/workbook.xml", f"<workbook><!-- {text} --></workbook>")
        book.writestr("xl/worksheets/sheet1.xml", f"<worksheet><v>{text}</v></worksheet>")
    return out.getvalue()


class FakeGet:
    """The fetch: a list of answers by URL prefix. Records every URL asked."""

    def __init__(self, answers=None, body: bytes = b""):
        self.answers = answers or {}
        self.body = body
        self.urls: list[str] = []

    def __call__(self, url: str) -> sl.Hop:
        self.urls.append(url)
        for prefix, (status, headers, body) in self.answers.items():
            if url.startswith(prefix):
                data = body
                return sl.Hop(status, headers, lambda n=-1, d=data: d if n is None or n < 0 else d[:n])
        data = self.body
        return sl.Hop(200, {"content-type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
                      lambda n=-1, d=data: d if n is None or n < 0 else d[:n])


class FakeStore(SqliteJobStore):
    """068 on a dict: operator-only, the guild's kept link, the 052 pieces, and `unchanged` for the newest finished
    job's bytes. Files and jobs are the same records a file upload makes (sha256 of the joined bytes)."""

    def __init__(self, path: Path):
        super().__init__(path)
        self.roles = {OPERATOR: "operator", APPROVER: "approver", MEMBER: "member"}
        self.link: str | None = None
        self.files: list[dict] = []  # {sha256, bytes}
        self.jobs: list[dict] = []  # {id, status, sha256, runner}
        self.uploads: dict[str, dict] = {}
        self.calls: list[str] = []
        self.fetched = 0

    def _who(self, actor):
        if self.roles.get(actor) != "operator":
            raise DbError("not_staff")

    def sheet_link_prepare(self, guild, actor, sheet_id):
        self.calls.append("prepare")
        self._who(actor)
        sheet = sheet_id or self.link
        if not sheet:
            raise DbError("no_sheet_link")
        if any(job["status"] in ("queued", "running") for job in self.jobs):
            raise DbError("job_active")
        return {"guild_id": "g", "sheet_id": sheet}

    def sheet_link_begin(self, guild, actor, sheet_id, size, sha256):
        self.calls.append("begin")
        self._who(actor)
        done = [job for job in self.jobs if job["status"] not in ("queued", "running")]
        if done and done[-1]["status"] in ("confirmed", "unchanged") and done[-1]["sha256"] == sha256:
            self.link = sheet_id
            self.fetched += 1
            return {"unchanged": True, "job_id": done[-1]["id"]}
        upload = str(uuid.uuid4())
        self.uploads[upload] = {"sheet": sheet_id, "size": size, "sha256": sha256, "pieces": {}}
        return {"upload_id": upload, "chunk_bytes": 1024 * 1024, "chunk_count": (size + 1024 * 1024 - 1) // (1024 * 1024),
                "size": size, "unchanged": False}

    def sheet_link_chunk(self, upload_id, actor, seq, b64):
        self.calls.append("chunk")
        self._who(actor)
        self.uploads[upload_id]["pieces"][seq] = base64.b64decode(b64)
        return {"seq": seq}

    def sheet_link_finish(self, upload_id, actor, runner):
        self.calls.append("finish")
        self._who(actor)
        up = self.uploads.pop(upload_id)
        data = b"".join(up["pieces"][i] for i in sorted(up["pieces"]))
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != up["size"] or digest != up["sha256"]:
            raise DbError("upload_hash_mismatch")
        self.files.append({"sha256": digest, "bytes": data})
        job = {"id": str(uuid.uuid4()), "status": "queued", "sha256": digest, "runner": runner}
        self.jobs.append(job)
        self.link = up["sheet"]
        self.fetched += 1
        return {"job_id": job["id"], "file_id": str(len(self.files)), "sha256": digest, "runner": runner}


class ParseTest(unittest.TestCase):
    def test_google_sheets_links_give_the_id_and_ignore_gid_usp_and_the_path(self):
        for link in (
            f"https://docs.google.com/spreadsheets/d/{SHEET}",
            f"https://docs.google.com/spreadsheets/d/{SHEET}/",
            f"https://docs.google.com/spreadsheets/d/{SHEET}/edit?usp=sharing",
            f"https://docs.google.com/spreadsheets/d/{SHEET}/edit?gid=123#gid=123",
            f"  https://DOCS.google.com/spreadsheets/d/{SHEET}/view  ",
        ):
            self.assertEqual(sl.sheet_id_of(link), SHEET, link)
        self.assertEqual(sl.export_url(SHEET), f"https://docs.google.com/spreadsheets/d/{SHEET}/export?format=xlsx")

    def test_anything_else_is_not_a_sheet_link(self):
        for link in (
            "",
            "not a link",
            f"http://docs.google.com/spreadsheets/d/{SHEET}/edit",  # not https
            f"https://docs.google.com.evil.test/spreadsheets/d/{SHEET}",  # look-alike host
            f"https://evil.test/docs.google.com/spreadsheets/d/{SHEET}",
            f"https://user@docs.google.com/spreadsheets/d/{SHEET}",  # userinfo
            f"https://docs.google.com@evil.test/spreadsheets/d/{SHEET}",
            f"https://docs.google.com:8443/spreadsheets/d/{SHEET}",  # a port
            f"https://drive.google.com/file/d/{SHEET}/view",  # another Google app
            f"https://docs.google.com/document/d/{SHEET}/edit",
            "https://docs.google.com/spreadsheets/d/short/edit",  # id under 20
            f"https://docs.google.com/spreadsheets/d/e/{SHEET}/pubhtml",  # a published copy, not the sheet
            f"https://docs.google.com/spreadsheets/d/{SHEET}%2F..%2Fx",
            f"https://docs.google.com/spreadsheets/d/{SHEET} /edit",
            "https://127.0.0.1/spreadsheets/d/" + SHEET,
            "file:///etc/passwd",
        ):
            with self.subTest(link=link), self.assertRaises(sl.SheetLinkError) as caught:
                sl.sheet_id_of(link)
            self.assertEqual(caught.exception.code, "not_sheet_link")


class FetchTest(unittest.TestCase):
    def test_redirect_to_googleusercontent_is_followed_and_gives_the_bytes(self):
        book = workbook()
        get = FakeGet({sl.export_url(SHEET): (307, {"location": "https://doc-0s-sheets.googleusercontent.com/export/x"}, b"")}, body=book)
        self.assertEqual(sl.fetch_export(SHEET, get=get), book)
        self.assertEqual(get.urls, [sl.export_url(SHEET), "https://doc-0s-sheets.googleusercontent.com/export/x"])

    def test_a_private_sheet_is_not_shared(self):
        cases = {
            "sign_in_redirect": (302, {"location": "https://accounts.google.com/ServiceLogin?continue=x"}, b""),
            "unauthorized": (401, {}, b""),
            "forbidden": (403, {}, b""),
            "sign_in_page": (200, {"content-type": "text/html; charset=utf-8"}, b"<html>sign in</html>"),
        }
        for name, answer in cases.items():
            get = FakeGet({sl.export_url(SHEET): answer})
            with self.subTest(name), self.assertRaises(sl.SheetLinkError) as caught:
                sl.fetch_export(SHEET, get=get)
            self.assertEqual(caught.exception.code, "not_shared")

    def test_a_redirect_to_another_host_is_never_followed(self):
        for target in ("https://evil.test/x", "http://doc-0s.googleusercontent.com/x", "https://169.254.169.254/latest",
                       "https://googleusercontent.com.evil.test/x"):
            get = FakeGet({sl.export_url(SHEET): (302, {"location": target}, b"")}, body=workbook())
            with self.subTest(target), self.assertRaises(sl.SheetLinkError) as caught:
                sl.fetch_export(SHEET, get=get)
            self.assertEqual(caught.exception.code, "fetch_failed")
            self.assertEqual(get.urls, [sl.export_url(SHEET)])

    def test_too_big_not_xlsx_missing_and_a_redirect_loop(self):
        big = b"PK\x03\x04" + b"0" * 2048
        with self.assertRaises(sl.SheetLinkError) as caught:
            sl.fetch_export(SHEET, max_bytes=1024, get=FakeGet(body=big))
        self.assertEqual(caught.exception.code, "file_too_large")
        with self.assertRaises(sl.SheetLinkError) as caught:
            sl.fetch_export(SHEET, get=FakeGet({sl.export_url(SHEET): (200, {"content-type": "text/csv"}, b"a,b\n1,2")}))
        self.assertEqual(caught.exception.code, "not_xlsx")
        with self.assertRaises(sl.SheetLinkError) as caught:
            sl.fetch_export(SHEET, get=FakeGet({sl.export_url(SHEET): (404, {}, b"")}))
        self.assertEqual(caught.exception.code, "sheet_not_found")
        loop = FakeGet({"https://": (302, {"location": "https://docs.google.com/spreadsheets/d/x/export"}, b"")})
        with self.assertRaises(sl.SheetLinkError) as caught:
            sl.fetch_export(SHEET, get=loop)
        self.assertEqual(caught.exception.code, "fetch_failed")
        self.assertEqual(len(loop.urls), sl.MAX_REDIRECTS + 1)

    def test_zip_limits(self):
        sl.inspect_zip(workbook())
        with self.assertRaises(sl.SheetLinkError):
            sl.inspect_zip(b"PK\x03\x04 not really a zip")
        bomb = io.BytesIO()
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as book:
            book.writestr("xl/worksheets/sheet1.xml", b"0" * (2 * 1024 * 1024))  # ratio far over 100
        with self.assertRaises(sl.SheetLinkError):
            sl.inspect_zip(bomb.getvalue())


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = FakeStore(self.dir / "jobs.sqlite")
        self.book = workbook("first")
        self.get = FakeGet(body=self.book)
        settings = Settings(token=TOKEN, work_dir=self.dir / "work", runner="modal")
        app = create_app(settings, self.store, sheet_link_options={"get": self.get})
        self.client = TestClient(app)
        self.log = io.StringIO()
        joblog.set_stream(self.log)

    def tearDown(self):
        joblog.set_stream(None)
        self.tmp.cleanup()

    def post(self, body, token=TOKEN):
        return self.client.post("/intake/sheet-link", json={"guild": "g-zeus", **body}, headers={"x-job-token": token})

    def test_needs_the_token(self):
        res = self.post({"actor": OPERATOR, "url": LINK}, token="wrong")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(self.get.urls, [])

    def test_a_non_google_link_is_refused_before_any_database_call_or_fetch(self):
        for link in ("https://evil.test/spreadsheets/d/" + SHEET, "http://docs.google.com/spreadsheets/d/" + SHEET,
                     "https://docs.google.com/spreadsheets/d/short", "javascript:alert(1)"):
            res = self.post({"actor": OPERATOR, "url": link})
            self.assertEqual(res.status_code, 400, link)
            self.assertEqual(res.json()["detail"], "not_sheet_link")
        self.assertEqual(self.get.urls, [])
        self.assertEqual(self.store.calls, [])

    def test_a_good_link_is_fetched_stored_like_an_upload_and_queues_one_job(self):
        res = self.post({"actor": OPERATOR, "url": LINK})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["queued"])
        self.assertFalse(body["unchanged"])
        digest = hashlib.sha256(self.book).hexdigest()
        self.assertEqual(body["sha256"], digest)
        self.assertEqual(self.get.urls, [sl.export_url(SHEET)])  # the export of that id, nothing else
        self.assertEqual(self.store.calls, ["prepare", "begin", "chunk", "finish"])
        self.assertEqual(self.store.files[0]["bytes"], self.book)  # the same bytes, the same hash as a file upload
        self.assertEqual(self.store.jobs[0]["sha256"], digest)
        self.assertEqual(self.store.jobs[0]["runner"], "modal")
        self.assertEqual(self.store.link, SHEET)
        logged = self.log.getvalue()
        self.assertNotIn(SHEET, logged)
        self.assertNotIn("docs.google.com", logged)
        line = json.loads(logged.strip().splitlines()[-1])
        self.assertEqual((line["event"], line["status"], line["sheet"]), ("sheet_link", "queued", sl.sheet_tag(SHEET)))

    def test_the_same_content_again_is_unchanged_and_queues_nothing(self):
        self.assertEqual(self.post({"actor": OPERATOR, "url": LINK}).status_code, 200)
        self.store.jobs[0]["status"] = "confirmed"  # the analysis ended
        again = self.post({"actor": OPERATOR, "refetch": True})
        self.assertEqual(again.status_code, 200, again.text)
        self.assertTrue(again.json()["unchanged"])
        self.assertFalse(again.json()["queued"])
        self.assertEqual(len(self.store.jobs), 1)
        self.assertEqual(len(self.store.files), 1)

    def test_a_shuffled_google_export_of_the_same_cells_is_unchanged(self):
        left, right, _changed = shuffled_pair()
        self.assertNotEqual(left, right)
        self.get.body = left
        first = self.post({"actor": OPERATOR, "url": LINK})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertTrue(first.json()["queued"])
        self.assertFalse(first.json()["unchanged"])
        self.store.jobs[0]["status"] = "confirmed"
        self.get.body = right
        again = self.post({"actor": OPERATOR, "refetch": True})
        self.assertEqual(again.status_code, 200, again.text)
        self.assertTrue(again.json()["unchanged"])
        self.assertFalse(again.json()["queued"])
        self.assertEqual(again.json()["sha256"], first.json()["sha256"])
        self.assertEqual(len(self.store.jobs), 1)
        self.assertEqual(len(self.store.files), 1)

    def test_refetch_fetches_the_kept_link_and_new_content_queues_a_new_job(self):
        self.post({"actor": OPERATOR, "url": LINK})
        self.store.jobs[0]["status"] = "confirmed"
        self.get.body = workbook("second")
        res = self.post({"actor": OPERATOR, "refetch": True, "url": "https://evil.test/ignored"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["queued"])
        self.assertEqual(self.get.urls, [sl.export_url(SHEET), sl.export_url(SHEET)])
        self.assertEqual(len(self.store.jobs), 2)

    def test_refetch_without_a_kept_link(self):
        res = self.post({"actor": OPERATOR, "refetch": True})
        self.assertEqual((res.status_code, res.json()["detail"]), (404, "no_sheet_link"))
        self.assertEqual(self.get.urls, [])

    def test_approver_and_member_are_refused_before_any_fetch(self):
        for actor in (APPROVER, MEMBER):
            res = self.post({"actor": actor, "url": LINK})
            self.assertEqual((res.status_code, res.json()["detail"]), (403, "not_staff"))
        self.assertEqual(self.get.urls, [])
        self.assertEqual(self.store.files, [])

    def test_a_private_sheet_answers_not_shared_and_stores_nothing(self):
        self.get.answers = {sl.export_url(SHEET): (302, {"location": "https://accounts.google.com/v3/signin/x"}, b"")}
        res = self.post({"actor": OPERATOR, "url": LINK})
        self.assertEqual((res.status_code, res.json()["detail"]), (403, "not_shared"))
        self.assertEqual(self.store.files, [])
        self.assertNotIn("begin", self.store.calls)

    def test_the_showcase_cap_the_face_passes_applies_to_the_fetch(self):
        res = self.post({"actor": OPERATOR, "url": LINK, "max_bytes": 64})
        self.assertEqual((res.status_code, res.json()["detail"]), (413, "file_too_large"))
        self.assertEqual(self.store.files, [])

    def test_a_job_already_running_is_refused_before_the_fetch(self):
        self.post({"actor": OPERATOR, "url": LINK})  # queued, not finished
        res = self.post({"actor": OPERATOR, "refetch": True})
        self.assertEqual((res.status_code, res.json()["detail"]), (409, "job_active"))
        self.assertEqual(len(self.get.urls), 1)

    def test_the_local_sqlite_store_has_no_link_path(self):
        app = create_app(Settings(token=TOKEN, work_dir=self.dir / "w2"), SqliteJobStore(self.dir / "plain.sqlite"),
                         sheet_link_options={"get": self.get})
        res = TestClient(app).post("/intake/sheet-link", json={"guild": "g-zeus", "actor": OPERATOR, "url": LINK},
                                   headers={"x-job-token": TOKEN})
        self.assertEqual((res.status_code, res.json()["detail"]), (501, "sheet_link_off"))
        self.assertEqual(self.get.urls, [])


DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")


@unittest.skipUnless(DSN and shutil.which("psql"), "needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-068) and psql")
class PostgresTest(unittest.TestCase):
    """The real 068 functions: the link path writes the same ingest_files/ingest_jobs rows a chunked upload writes."""

    def setUp(self):
        from jobserver.pgstore import PostgresJobStore, PsqlRunner

        self.run = PsqlRunner(DSN, local_only=True)
        self.store = PostgresJobStore(self.run)
        self.slug = f"link-{uuid.uuid4().hex[:10]}"
        self.users = {role: str(uuid.uuid4()) for role in ("operator", "approver", "member")}
        game = self.q("select id from guildops_v07.games where slug = 'zeus'")[0]["id"]
        self.run.execute("insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (:'g'::uuid, :'s', false, :'s');",
                         g=game, s=self.slug)
        for role, user in self.users.items():
            self.run.execute(
                "insert into guildops_v07.users (id, display_name) values (:'u'::uuid, :'n'); "
                "insert into guildops_v07.memberships (user_id, guild_id, role) values (:'u'::uuid, guildops_v07.guild_uuid(:'s'), :'r');",
                u=user, n=f"synthetic-{role}", s=self.slug, r=role)
        self.tmp = tempfile.TemporaryDirectory()
        self.get = FakeGet(body=workbook("pg-first"))
        settings = Settings(token=TOKEN, work_dir=Path(self.tmp.name), runner="modal")
        self.client = TestClient(create_app(settings, self.store, sheet_link_options={"get": self.get}))

    def tearDown(self):
        # leave no queued job behind: other tests' servers (runner modal) drain the shared queue
        self.run.execute("update guildops_v07.ingest_jobs set status = 'failed' "
                         "where guild_id = guildops_v07.guild_uuid(:'s') and status in ('queued', 'running')", s=self.slug)
        self.tmp.cleanup()

    def q(self, sql, **params):
        return self.run.rows(f"select coalesce(json_agg(t), '[]') from ({sql}) t", **params)

    def post(self, body):
        return self.client.post("/intake/sheet-link", json={"guild": self.slug, **body}, headers={"x-job-token": TOKEN})

    def test_link_upload_writes_the_upload_rows_and_unchanged_reuses_them(self):
        res = self.post({"actor": self.users["operator"], "url": LINK})
        self.assertEqual(res.status_code, 200, res.text)
        digest = hashlib.sha256(workbook("pg-first")).hexdigest()
        files = self.q("select f.sha256, f.size_bytes from guildops_v07.ingest_files f where f.guild_id = guildops_v07.guild_uuid(:'s')", s=self.slug)
        self.assertEqual(files, [{"sha256": digest, "size_bytes": len(workbook("pg-first"))}])
        jobs = self.q("select j.id, j.status, j.runner, j.workbook_ref from guildops_v07.ingest_jobs j where j.guild_id = guildops_v07.guild_uuid(:'s')", s=self.slug)
        self.assertEqual([(j["status"], j["runner"]) for j in jobs], [("queued", "modal")])
        self.assertTrue(jobs[0]["workbook_ref"].startswith("ingest_files:"))
        # the worker reads it like any upload once the job runs (other tests' guilds may hold older queued jobs)
        self.run.execute("update guildops_v07.ingest_jobs set status = 'running' where id = :'j'::uuid", j=jobs[0]["id"])
        self.assertEqual(self.store.read_file(jobs[0]["id"]), workbook("pg-first"))
        link = self.q("select sheet_id, last_result, last_sha256 from guildops_v07.ingest_sheet_links where guild_id = guildops_v07.guild_uuid(:'s')", s=self.slug)
        self.assertEqual(link, [{"sheet_id": SHEET, "last_result": "queued", "last_sha256": digest}])
        self.assertEqual(self.q("select count(*) as n from guildops_v07.ingest_uploads where guild_id = guildops_v07.guild_uuid(:'s')", s=self.slug)[0]["n"], 0)
        # the analysis confirmed these bytes; the same content again is unchanged with no new file or job
        self.run.execute("update guildops_v07.ingest_jobs set status = 'confirmed', workbook_sha256 = :'d' where id = :'j'::uuid", d=digest, j=jobs[0]["id"])
        self.run.execute("update guildops_v07.ingest_jobs set confirmed_hash = null where id = :'j'::uuid", j=jobs[0]["id"])
        again = self.post({"actor": self.users["operator"], "refetch": True})
        self.assertEqual(again.status_code, 200, again.text)
        self.assertTrue(again.json()["unchanged"])
        self.assertEqual(self.q("select count(*) as n from guildops_v07.ingest_jobs where guild_id = guildops_v07.guild_uuid(:'s')", s=self.slug)[0]["n"], 1)
        # a changed sheet behind the same link queues a second job
        self.get.body = workbook("pg-second")
        third = self.post({"actor": self.users["operator"], "refetch": True})
        self.assertEqual(third.status_code, 200, third.text)
        self.assertTrue(third.json()["queued"])

    def test_approver_and_member_are_refused_by_the_sql(self):
        for role in ("approver", "member"):
            res = self.post({"actor": self.users[role], "url": LINK})
            self.assertEqual((res.status_code, res.json()["detail"]), (403, "not_staff"), role)
        self.assertEqual(self.get.urls, [])
        # and the begin itself refuses them even past the prepare (a caller that skipped it)
        with self.assertRaises(DbError) as caught:
            self.store.sheet_link_begin(self.slug, self.users["approver"], SHEET, 10, "0" * 64)
        self.assertEqual(caught.exception.code, "not_staff")

    def test_the_face_read_says_operator_only_and_never_the_sheet_id(self):
        self.post({"actor": self.users["operator"], "url": LINK})
        for role, seen in (("operator", True), ("approver", False), ("member", False)):
            rows = self.q("select guildops_v07.ingest_sheet_link_read(:'s') as r from (select set_config('app.user_id', :'u', true)) x",
                          s=self.slug, u=self.users[role])
            out = rows[0]["r"]
            self.assertEqual(out is not None, seen, role)
            if out:
                self.assertEqual(out["last_result"], "queued")
                self.assertNotIn(SHEET, json.dumps(out))


if __name__ == "__main__":
    unittest.main()
