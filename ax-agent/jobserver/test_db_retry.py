"""The job server survives transient database connection failures (2026-12-01 real uploads, transaction pooler :6543).

A fake `psql` on PATH stands in for the database: it answers the job server's 030/044/048 calls for one synthetic job
and fails a chosen call N times with a chosen psql error text. Synthetic workbook only; no database is touched.
Run: product/bin/ax-pipeline test.

Bad cases that must fail: a connect error that kills the job (it is retried and the job confirms); a SQL error that is
retried; a claim retried after its connection was lost mid-statement (it could claim a second job); a step write that
fails the job; a failed job whose issue says only `DbError`; a DSN, host, address or user in the log or the issue row.
"""

from __future__ import annotations

import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver import joblog  # noqa: E402
from jobserver.pgstore import DbError, PostgresJobStore, PsqlRunner, classify, clean_line  # noqa: E402
from jobserver.worker import Settings, process_next  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402

HOST = "aws-0-synth-region.pooler.example"
ADDR = "10.11.12.13"
USER = "guildops_worker_login.synthref"
PASSWORD = "synthetic-pass-xyz"
DSN = f"postgres://{USER}:{PASSWORD}@{HOST}:6543/postgres"
SECRETS = (HOST, ADDR, USER, PASSWORD, "synthref", "6543", "postgres://")

CONNECT_REFUSED = (f'psql: error: connection to server at "{HOST}" ({ADDR}), port 6543 failed: Connection refused\n'
                   "\tIs the server running on that host and accepting TCP/IP connections?\n")
MAX_CLIENTS = f'psql: error: connection to server at "{HOST}" ({ADDR}), port 6543 failed: FATAL:  Max client connections reached\n'
TIMEOUT = f'psql: error: connection to server at "{HOST}" ({ADDR}), port 6543 failed: timeout expired\n'
LOST = ("psql:<stdin>:1: server closed the connection unexpectedly\n"
        "\tThis probably means the server terminated abnormally\n\tbefore or while processing the request.\n"
        "psql:<stdin>:1: error: connection to server was lost\n")
AUTH = f'psql: error: connection to server at "{HOST}" ({ADDR}), port 6543 failed: FATAL:  password authentication failed for user "{USER}"\n'
REFUSAL = "psql:<stdin>:1: ERROR:  job_not_confirmed\nCONTEXT:  PL/pgSQL function guildops_v07.ingest_job_store_power(uuid,jsonb) line 12 at RAISE\n"
CONSTRAINT = ('psql:<stdin>:1: ERROR:  duplicate key value violates unique constraint "ingest_jobs_pkey"\n'
              "DETAIL:  Key (id)=(synthetic-member-name) already exists.\n")

JOB = "11111111-2222-4333-8444-555555555555"
FAKE_PSQL = r'''#!@PYTHON@
import base64, hashlib, json, os, re, sys
state_dir = os.environ["FAKE_PSQL_DIR"]
cfg = json.load(open(os.path.join(state_dir, "config.json")))
path = os.path.join(state_dir, "state.json")
state = json.load(open(path)) if os.path.exists(path) else {"claimed": False, "status": "queued", "counts": {}, "calls": []}
args = sys.argv[1:]
params = {}
for i, arg in enumerate(args):
    if arg == "-v" and "=" in args[i + 1]:
        key, value = args[i + 1].split("=", 1)
        params[key] = value
sql = sys.stdin.read()
m = re.search(r"guildops_v07\.(\w+)\(", sql)
fn = m.group(1) if m else "other"
state["calls"].append(fn)
n = state["counts"].get(fn, 0)
state["counts"][fn] = n + 1
fail = cfg.get("fail", {}).get(fn)

def save():
    json.dump(state, open(path, "w"))

def die(text, code):
    save()
    sys.stderr.write(text)
    sys.exit(code)

if fail and n < fail["times"] and not fail.get("after"):
    die(fail["stderr"], fail["exit"])
out = ""
if fn == "ingest_claim_job":
    if not state["claimed"]:
        state["claimed"] = True
        state["status"] = "running"
        out = json.dumps([{"job_id": cfg["job"], "guild_id": "g-1", "guild_slug": "synth-guild", "game": "zeus",
                           "actor": "operator-1", "file_id": "f-1", "fresh_classify": False, "rerun_of": None}])
    else:
        out = "[]"
elif fn == "ingest_job_file":
    data = open(cfg["book"], "rb").read()
    out = json.dumps([{"sha256": hashlib.sha256(data).hexdigest(), "b64": base64.b64encode(data).decode()}])
elif fn == "ingest_job_step":
    state["step"] = params.get("step")
elif fn == "ingest_job_finish":
    if state["status"] != "running":
        die("psql:<stdin>:1: ERROR:  job_not_running\nCONTEXT:  PL/pgSQL function guildops_v07.ingest_job_finish line 9 at RAISE\n", 3)
    state["status"] = params["status"]
    state["run_id"] = params["run"]
    state["summary"] = json.loads(params["summary"])
    state["issues"] = json.loads(params["issues"])
    state["finishes"] = state.get("finishes", 0) + 1
elif fn == "ingest_job_read":
    out = json.dumps([{"id": cfg["job"], "status": state["status"], "run_id": state.get("run_id"),
                       "summary": state.get("summary"), "issues": state.get("issues", [])}])
elif fn in ("ingest_job_store_power", "ingest_job_store_binding"):
    out = json.dumps([{"items": 0, "unplaced": 0, "candidates": 0}])
else:
    out = "[]"
if fail and n < fail["times"] and fail.get("after"):
    die(fail["stderr"], fail["exit"])  # the statement ran (and committed), then the connection broke
save()
if out:
    print(out)
'''


class FakePsql(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        script = self.bin / "psql"
        script.write_text(FAKE_PSQL.replace("@PYTHON@", sys.executable), encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        self.state_dir = self.dir / "state"
        self.state_dir.mkdir()
        self.book = simple_book(self.dir / "book.xlsx")
        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}", "FAKE_PSQL_DIR": str(self.state_dir)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.stream = io.StringIO()
        joblog.set_stream(self.stream)
        self.addCleanup(joblog.set_stream, None)
        self.sleeps: list[float] = []
        self.runner = PsqlRunner(DSN, sleep=self.sleeps.append)  # "psql" from PATH: the fake
        self.store = PostgresJobStore(self.runner, "test-worker")
        self.settings = Settings(token="t", work_dir=self.dir / "work", model_cache_dir=self.dir / "c",
                                 review_store=self.dir / "r", model="none")
        self.configure()

    def tearDown(self):
        self.tmp.cleanup()

    def configure(self, **fail):
        (self.state_dir / "config.json").write_text(json.dumps({"job": JOB, "book": str(self.book), "fail": fail}))

    def state(self) -> dict:
        return json.loads((self.state_dir / "state.json").read_text())

    def log_text(self) -> str:
        return self.stream.getvalue()

    def log_rows(self) -> list[dict]:
        return [json.loads(text) for text in self.log_text().splitlines() if text.strip()]

    def assertNoSecrets(self, text: str):
        for secret in SECRETS:
            self.assertNotIn(secret, text)


class RetryTest(FakePsql):
    def test_connect_errors_are_retried_and_the_job_confirms(self):
        self.configure(
            ingest_claim_job={"times": 2, "stderr": CONNECT_REFUSED, "exit": 2},
            ingest_job_file={"times": 1, "stderr": MAX_CLIENTS, "exit": 2},
            ingest_job_step={"times": 3, "stderr": TIMEOUT, "exit": 2},
            ingest_job_finish={"times": 2, "stderr": CONNECT_REFUSED, "exit": 2},
        )
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        state = self.state()
        self.assertEqual((state["status"], state["finishes"]), ("confirmed", 1))
        self.assertEqual(state["counts"]["ingest_claim_job"], 3)
        self.assertEqual(state["counts"]["ingest_job_finish"], 3)
        self.assertEqual(self.sleeps[:2], [0.5, 1.5])  # the backoff between tries
        self.assertFalse([row for row in self.log_rows() if row["event"] == "worker_error"])

    def test_a_sql_error_is_not_retried(self):
        self.configure(ingest_job_store_power={"times": 5, "stderr": REFUSAL, "exit": 3})
        with self.assertRaises(DbError) as caught:
            self.store.store_power(JOB, {"rows": []})
        self.assertEqual(caught.exception.message, "job_not_confirmed")  # the store maps the refusal to its code
        self.assertEqual(self.state()["counts"]["ingest_job_store_power"], 1)
        self.assertEqual(self.sleeps, [])

    def test_a_connect_error_that_never_ends_gives_up_after_three_retries(self):
        self.configure(ingest_job_read={"times": 99, "stderr": CONNECT_REFUSED, "exit": 2})
        with self.assertRaises(DbError) as caught:
            self.store.get(JOB)
        self.assertEqual(self.state()["counts"]["ingest_job_read"], 4)
        self.assertEqual(self.sleeps, [0.5, 1.5, 4.0])
        self.assertEqual(caught.exception.code, "db_connect")
        self.assertNoSecrets(caught.exception.message + caught.exception.line)

    def test_a_lost_connection_retries_an_idempotent_step_but_never_a_claim(self):
        self.configure(ingest_job_step={"times": 1, "stderr": LOST, "exit": 2, "after": True})
        self.store.step(JOB, "frame")
        self.assertEqual(self.state()["counts"]["ingest_job_step"], 2)
        self.configure(ingest_claim_job={"times": 1, "stderr": LOST, "exit": 2, "after": True})
        with self.assertRaises(DbError) as caught:
            self.store.claim()
        self.assertEqual(caught.exception.code, "db_lost")
        self.assertEqual(self.state()["counts"]["ingest_claim_job"], 1)  # one claim, never a second job

    def test_a_finish_that_committed_before_the_connection_broke_is_not_applied_twice(self):
        self.configure(ingest_job_finish={"times": 1, "stderr": LOST, "exit": 2, "after": True})
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        state = self.state()
        self.assertEqual((state["status"], state["finishes"]), ("confirmed", 1))
        self.assertEqual(state["counts"]["ingest_job_finish"], 2)  # the retry met job_not_running and read the row back

    def test_a_finish_refused_for_another_result_still_raises(self):
        self.configure()
        self.store.claim()
        self.store.finish(JOB, {"status": "failed", "run_id": "", "ran_on": "local"})
        with self.assertRaises(DbError):
            self.store.finish(JOB, {"status": "confirmed", "run_id": "run-2", "ran_on": "local"})


class StepAndCauseTest(FakePsql):
    def test_a_step_write_that_keeps_failing_does_not_fail_the_job(self):
        self.configure(ingest_job_step={"times": 999, "stderr": CONNECT_REFUSED, "exit": 2})
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(self.state()["status"], "confirmed")
        errors = [row for row in self.log_rows() if row["event"] == "worker_error"]
        self.assertTrue(errors)
        self.assertTrue(all(row["where"] == "step" and row["code"] == "db_connect" for row in errors), errors)
        self.assertEqual(errors[0]["cause"], "connection to server failed: Connection refused")
        self.assertNoSecrets(self.log_text())
        self.assertFalse(any("dropped" in row for row in self.log_rows()))

    def test_a_file_read_that_cannot_connect_fails_the_job_with_a_clean_cause(self):
        self.configure(ingest_job_file={"times": 999, "stderr": CONNECT_REFUSED, "exit": 2})
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "failed")
        issue = self.state()["issues"][0]
        self.assertEqual((issue["kind"], issue["code"]), ("workbook_unreadable", "db_connect"))
        read = [row for row in self.log_rows() if row["event"] == "worker_error" and row["where"] == "read"]
        self.assertEqual(read[0]["cause"], "connection to server failed: Connection refused")
        self.assertNoSecrets(self.log_text() + json.dumps(self.state()))

    def test_a_job_that_dies_on_a_db_error_keeps_the_cause_not_just_dberror(self):
        _kind, code, line = classify(CONSTRAINT)
        with mock.patch("jobserver.worker.run_pipeline", side_effect=DbError("x", kind="sql", code=code, line=line)):
            result = process_next(self.store, self.settings)
        self.assertEqual(result["fail_code"], "worker_exception")
        issue = self.state()["issues"][0]
        self.assertEqual(issue["code"], "db_sql:duplicate_key_value_violates_unique_constraint")
        self.assertNotEqual(issue["code"].lower(), "dberror")
        job = [row for row in self.log_rows() if row["event"] == "worker_error" and row["where"] == "job"][0]
        self.assertEqual(job["code"], issue["code"])
        self.assertEqual(job["cause"], "ERROR: duplicate key value violates unique constraint")
        self.assertNotIn("synthetic-member-name", self.log_text() + json.dumps(self.state()))


class ClassifyTest(unittest.TestCase):
    def test_each_psql_error_gets_its_kind(self):
        cases = {
            CONNECT_REFUSED: ("connect", "db_connect"),
            MAX_CLIENTS: ("connect", "db_connect"),
            TIMEOUT: ("connect", "db_connect"),
            'psql: error: could not translate host name "x.example" to address: nodename nor servname provided\n': ("connect", "db_connect"),
            "psql: error: connection to server failed: FATAL:  sorry, too many clients already\n": ("connect", "db_connect"),
            "psql: error: connection to server failed: SSL SYSCALL error: EOF detected\n": ("connect", "db_connect"),
            LOST: ("lost", "db_lost"),
            "psql:<stdin>:1: SSL SYSCALL error: Connection reset by peer\n": ("lost", "db_lost"),
            AUTH: ("connect_fatal", "db_connect_fatal"),
            REFUSAL: ("sql", "db_sql:job_not_confirmed"),
            CONSTRAINT: ("sql", "db_sql:duplicate_key_value_violates_unique_constraint"),
            'psql:<stdin>:1: ERROR:  invalid input syntax for type uuid: "not-a-uuid"\n': ("sql", "db_sql:invalid_input_syntax_for_type_uuid"),
            "psql:<stdin>:1: ERROR:  canceling statement due to statement timeout\n": ("sql", "db_sql:canceling_statement_due_to_statement_timeout"),
        }
        for stderr, want in cases.items():
            kind, code, line = classify(stderr)
            self.assertEqual((kind, code), want, stderr)
            for secret in SECRETS:
                self.assertNotIn(secret, line)

    def test_the_line_has_no_host_address_user_or_dsn(self):
        line = clean_line(f"could not connect {DSN} host={HOST} user={USER} port=6543 at {ADDR}")
        for secret in SECRETS:
            self.assertNotIn(secret, line)
        self.assertEqual(clean_line(AUTH.splitlines()[0]),
                         "connection to server failed: FATAL: authentication failed for user")

    def test_a_log_cause_with_a_dsn_is_dropped(self):
        text = joblog.line("worker_error", where="step", cause=f"connect {DSN}")
        self.assertNotIn(PASSWORD, text)
        self.assertIn("cause", json.loads(text)["dropped"])


if __name__ == "__main__":
    unittest.main()
