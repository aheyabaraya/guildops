"""`product/bin/guildops-wire-worker`: wires the work server's secrets without a value ever being shown.

Runs the shipped script with fake `supabase`, `modal` and `vercel` executables that record their arguments, stdin and
the files they are handed. PATH holds only the fakes and the system folders, and HOME is a temp folder, so the real
CLIs and the real Modal/Vercel/Supabase logins cannot be reached from here.

Bad cases that must fail: a value in stdout/stderr (also when a CLI fails and prints its input back), a temp file
left behind, a wrong project ref, an empty or malformed API key, role SQL that grants table access; with
--skip-model-key a key prompt or a key in the Modal secret; with --local-env a local env file that is world-readable,
loses the other script's key, or sits inside the repo without being ignored by git (refused before anything changes).

The last class needs a throwaway LOCAL Postgres with guildops_v07 001-037 (product/db/v07/README.md):
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54359/guildops python3 -m unittest product.service.test_wire_worker
The fake supabase then applies the script's SQL there, and the test logs in as the new role with the generated password.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "product" / "bin" / "guildops-wire-worker"
ALLOWED_REF = "hexctebqzssokukdgirt"
POOLER_HOST = "aws-0-test.pooler.example"
KEY = "sk-ant-test-" + "Ab9_" * 12
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

FAKE = r'''#!{python}
import json, os, subprocess, sys
tool = os.path.basename(sys.argv[0])
args = sys.argv[1:]
stdin = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
files = {{}}
for a in args:
    if os.path.isfile(a):
        files[a] = open(a).read()
rec = {{"tool": tool, "args": args, "stdin": stdin, "files": files}}
with open(os.path.join(os.environ["FAKE_REC"], "calls.jsonl"), "a") as fh:
    fh.write(json.dumps(rec) + "\n")
if os.environ.get("FAKE_FAIL") == tool and not (tool == "vercel" and args[:2] == ["env", "rm"]):
    # a careless CLI: echo everything it was given back on stderr
    sys.stderr.write("error: " + " ".join(args) + "\nstdin: " + stdin + "\n" + "\n".join(files.values()) + "\n")
    sys.exit(1)
if tool == "supabase" and os.environ.get("FAKE_PSQL_DSN"):
    path = args[args.index("--file") + 1]
    done = subprocess.run([os.environ["FAKE_PSQL"], "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", os.environ["FAKE_PSQL_DSN"], "-f", path],
                          capture_output=True, text=True)
    sys.stderr.write(done.stderr)
    sys.exit(done.returncode)
print("fake " + tool + " ok")
'''


class Harness:
    def __init__(self, ref: str = ALLOWED_REF, extra_env: dict | None = None):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.bin, self.rec, self.tmp, self.home, self.work = (base / n for n in ("bin", "rec", "tmp", "home", "work"))
        for folder in (self.bin, self.rec, self.tmp, self.home, self.work / "supabase" / ".temp"):
            folder.mkdir(parents=True)
        for tool in ("supabase", "modal", "vercel"):
            path = self.bin / tool
            path.write_text(FAKE.format(python=sys.executable))
            path.chmod(0o755)
        (self.work / "supabase" / ".temp" / "project-ref").write_text(ref)
        (self.work / "supabase" / ".temp" / "pooler-url").write_text(f"postgresql://postgres.{ref}@{POOLER_HOST}:5432/postgres")
        self.path = f"{self.bin}:{SYSTEM_PATH}"
        for tool in ("supabase", "modal", "vercel"):  # never the real CLIs
            assert shutil.which(tool, path=self.path) == str(self.bin / tool), tool
        self.env = {"PATH": self.path, "HOME": str(self.home), "TMPDIR": str(self.tmp), "FAKE_REC": str(self.rec),
                    "GUILDOPS_WIRE_WORKDIR": str(self.work), "LANG": "C"}
        self.env.update(extra_env or {})

    def run(self, key: str = KEY + "\n", *args: str, **env) -> subprocess.CompletedProcess:
        return subprocess.run([str(SCRIPT), *args], input=key, capture_output=True, text=True, env={**self.env, **env}, timeout=60)

    def calls(self, tool: str | None = None) -> list[dict]:
        path = self.rec / "calls.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [row for row in rows if tool is None or row["tool"] == tool]

    def secret(self) -> dict:
        modal = self.calls("modal")[-1]
        return json.loads(next(iter(modal["files"].values())))

    def leftovers(self) -> list[str]:
        return [str(p) for p in self.tmp.rglob("*")]

    def close(self):
        self._tmp.cleanup()


class WireWorkerTest(unittest.TestCase):
    def setUp(self):
        self.h = Harness()

    def tearDown(self):
        self.h.close()

    def assert_hidden(self, done, values):
        for value in values:
            self.assertTrue(value)
            self.assertNotIn(value, done.stdout)
            self.assertNotIn(value, done.stderr)
        self.assertEqual(self.h.leftovers(), [])  # the SQL and JSON temp files are gone

    def test_wires_database_modal_and_vercel_without_showing_a_value(self):
        done = self.h.run()
        self.assertEqual(done.returncode, 0, done.stderr)
        secret = self.h.secret()
        self.assertEqual(sorted(secret), ["ANTHROPIC_API_KEY", "GUILDOPS_JOB_DB_DSN", "GUILDOPS_JOB_TOKEN"])
        self.assertEqual(secret["ANTHROPIC_API_KEY"], KEY)
        self.assertRegex(secret["GUILDOPS_JOB_TOKEN"], r"^[0-9a-f]{64}$")
        dsn = re.fullmatch(rf"postgresql://guildops_worker_login\.{ALLOWED_REF}:([0-9a-f]{{48}})@{re.escape(POOLER_HOST)}:6543/postgres\?sslmode=require",
                           secret["GUILDOPS_JOB_DB_DSN"])
        self.assertIsNotNone(dsn)
        password = dsn.group(1)

        supabase = self.h.calls("supabase")
        self.assertEqual(len(supabase), 1)
        self.assertEqual(supabase[0]["args"][:3], ["db", "query", "--linked"])
        sql = next(iter(supabase[0]["files"].values()))
        self.assertIn(f"password '{password}'", sql)

        modal = self.h.calls("modal")
        self.assertEqual(len(modal), 1)
        args = modal[0]["args"]
        self.assertEqual(args[:3], ["secret", "create", "guildops-ax-agent"])
        self.assertIn("--force", args)
        self.assertEqual(args[args.index("--from-json") + 1], next(iter(modal[0]["files"])))
        self.assertFalse(any(secret["GUILDOPS_JOB_TOKEN"] in a or KEY in a for a in args))  # values never in argv

        adds = [c for c in self.h.calls("vercel") if c["args"][:2] == ["env", "add"]]
        self.assertEqual([c["args"] for c in adds], [["env", "add", "GUILDOPS_JOB_TOKEN", "preview", "", "--yes"],
                                                     ["env", "add", "GUILDOPS_JOB_TOKEN", "production"]])
        self.assertEqual({c["stdin"] for c in adds}, {secret["GUILDOPS_JOB_TOKEN"]})
        for c in self.h.calls("vercel"):
            self.assertFalse(any(secret["GUILDOPS_JOB_TOKEN"] in a for a in c["args"]))
        self.assertIn("ANTHROPIC_API_KEY", done.stdout)
        self.assertIn("GUILDOPS_JOB_TOKEN (production): OK", done.stdout)
        self.assert_hidden(done, [KEY, password, secret["GUILDOPS_JOB_TOKEN"], secret["GUILDOPS_JOB_DB_DSN"]])

    def test_role_sql_grants_membership_and_no_table_access(self):
        self.assertEqual(self.h.run().returncode, 0)
        sql = next(iter(self.h.calls("supabase")[0]["files"].values())).lower()
        self.assertIn("create role guildops_worker_login login inherit password", sql)
        self.assertIn("grant guildops_worker to guildops_worker_login;", sql)
        grants = re.findall(r"\bgrant\b[^;]*;", sql)
        self.assertEqual(grants, ["grant guildops_worker to guildops_worker_login;"])  # the only grant
        for bad in (" on table", " on all tables", "superuser", "bypassrls", "createrole", "set role"):
            self.assertNotIn(bad, sql)
        self.assertIn("has table access", sql)  # the SQL itself refuses a role that can read the tables

    def test_rerun_rotates_password_and_token_everywhere(self):
        self.assertEqual(self.h.run().returncode, 0)
        first = self.h.secret()
        self.assertEqual(self.h.run().returncode, 0)
        second = self.h.secret()
        self.assertNotEqual(first["GUILDOPS_JOB_TOKEN"], second["GUILDOPS_JOB_TOKEN"])
        self.assertNotEqual(first["GUILDOPS_JOB_DB_DSN"], second["GUILDOPS_JOB_DB_DSN"])
        last_adds = [c for c in self.h.calls("vercel") if c["args"][:2] == ["env", "add"]][-2:]
        self.assertEqual({c["stdin"] for c in last_adds}, {second["GUILDOPS_JOB_TOKEN"]})
        password = second["GUILDOPS_JOB_DB_DSN"].split(":")[2].split("@")[0]
        self.assertIn(password, next(iter(self.h.calls("supabase")[-1]["files"].values())))

    def test_wrong_project_ref_is_refused_before_anything_runs(self):
        other = Harness(ref="abcdefghijklmnopqrst")
        try:
            done = other.run()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("not ax-guildops", done.stderr)
            self.assertEqual(other.calls(), [])
        finally:
            other.close()

    def test_missing_link_is_refused(self):
        (self.h.work / "supabase" / ".temp" / "project-ref").unlink()
        done = self.h.run()
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.h.calls(), [])

    def test_empty_or_blank_key_is_refused_and_nothing_changes(self):
        for key in ("", "\n", "   \n"):
            done = self.h.run(key)
            self.assertNotEqual(done.returncode, 0, repr(key))
            self.assertIn("empty", done.stderr)
            self.assertEqual(self.h.calls(), [])
            self.assertEqual(self.h.leftovers(), [])

    def test_malformed_key_is_refused_without_echoing_it(self):
        bad = 'sk-ant-"quote\\back'
        done = self.h.run(bad + "\n")
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn(bad, done.stdout + done.stderr)
        self.assertEqual(self.h.calls(), [])

    def test_a_pasted_key_with_spaces_is_trimmed(self):
        self.assertEqual(self.h.run(f"  {KEY}  \n").returncode, 0)
        self.assertEqual(self.h.secret()["ANTHROPIC_API_KEY"], KEY)

    def test_a_failing_modal_hides_values_and_removes_the_temp_file(self):
        done = self.h.run(FAKE_FAIL="modal")
        self.assertNotEqual(done.returncode, 0)
        secret = self.h.secret()  # what the fake was handed (and echoed back)
        self.assertIn("[hidden]", done.stderr)
        self.assertIn("run this script again", done.stderr)
        self.assertEqual([c for c in self.h.calls("vercel")], [])
        password = secret["GUILDOPS_JOB_DB_DSN"].split(":")[2].split("@")[0]
        self.assert_hidden(done, [KEY, password, secret["GUILDOPS_JOB_TOKEN"], secret["GUILDOPS_JOB_DB_DSN"]])

    def test_a_failing_supabase_hides_the_password_and_stops(self):
        done = self.h.run(FAKE_FAIL="supabase")
        self.assertNotEqual(done.returncode, 0)
        sql = next(iter(self.h.calls("supabase")[0]["files"].values()))
        password = re.search(r"password '([0-9a-f]{48})'", sql).group(1)
        self.assertIn("[hidden]", done.stderr)
        self.assertEqual(self.h.calls("modal") + self.h.calls("vercel"), [])
        self.assert_hidden(done, [KEY, password])

    def test_a_failing_vercel_hides_the_token(self):
        done = self.h.run(FAKE_FAIL="vercel")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("[hidden]", done.stderr)
        self.assertIn("GUILDOPS_JOB_TOKEN (preview): failed", done.stderr)
        secret = self.h.secret()
        self.assert_hidden(done, [KEY, secret["GUILDOPS_JOB_TOKEN"], secret["GUILDOPS_JOB_DB_DSN"]])

    def test_job_url_and_targets(self):
        url = "https://ws--guildops-ax-agent-serve.modal.run"
        done = self.h.run(KEY + "\n", "--job-url", url, GUILDOPS_WIRE_TARGETS="production")
        self.assertEqual(done.returncode, 0, done.stderr)
        adds = [(c["args"], c["stdin"]) for c in self.h.calls("vercel") if c["args"][:2] == ["env", "add"]]
        self.assertEqual([a for a, _ in adds], [["env", "add", "GUILDOPS_JOB_TOKEN", "production"], ["env", "add", "GUILDOPS_JOB_URL", "production"]])
        self.assertEqual(adds[1][1], url)

    def test_bad_job_url_or_target_is_refused_before_anything_runs(self):
        for args, env in ((("--job-url", "http://x.example"), {}), (("--job-url", "https://x.example/$(id)"), {}),
                          ((), {"GUILDOPS_WIRE_TARGETS": "staging"}), (("--nope",), {})):
            done = self.h.run(KEY + "\n", *args, **env)
            self.assertNotEqual(done.returncode, 0, args)
            self.assertEqual(self.h.calls(), [])


class WireWorkerSkipKeyAndLocalEnvTest(unittest.TestCase):
    """--skip-model-key (a Modal deploy without a model) and --local-env (the local model path's env file)."""

    def setUp(self):
        self.h = Harness()
        self.env_file = self.h.home / "secrets" / "remote-run.env"  # outside the repo
        self.h.env["GUILDOPS_REMOTE_ENV_FILE"] = str(self.env_file)

    def tearDown(self):
        self.h.close()

    def assert_hidden(self, done, values):
        WireWorkerTest.assert_hidden(self, done, values)

    def read_env_file(self) -> dict:
        return dict(line.split("=", 1) for line in self.env_file.read_text().splitlines())

    def test_skip_model_key_asks_for_nothing_and_the_secret_holds_two_keys(self):
        done = self.h.run("", "--skip-model-key")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("input hidden", done.stderr)  # no prompt at all
        secret = self.h.secret()
        self.assertEqual(sorted(secret), ["GUILDOPS_JOB_DB_DSN", "GUILDOPS_JOB_TOKEN"])
        self.assertIn("GUILDOPS_JOB_TOKEN GUILDOPS_JOB_DB_DSN OK", done.stdout)
        self.assertNotIn("ANTHROPIC_API_KEY", done.stdout)
        self.assertIn("guildops-modal deploy --no-model", done.stdout)
        self.assertFalse(self.env_file.exists())  # no --local-env, no file
        self.assert_hidden(done, [secret["GUILDOPS_JOB_TOKEN"], secret["GUILDOPS_JOB_DB_DSN"]])

    def test_a_later_plain_run_adds_the_key(self):
        self.assertEqual(self.h.run("", "--skip-model-key").returncode, 0)
        done = self.h.run()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.h.secret()["ANTHROPIC_API_KEY"], KEY)
        self.assertEqual(len(self.h.secret()), 3)

    def test_local_env_writes_a_mode_600_file_with_the_same_values_and_never_prints_them(self):
        done = self.h.run("", "--skip-model-key", "--local-env")
        self.assertEqual(done.returncode, 0, done.stderr)
        secret = self.h.secret()
        self.assertEqual(self.env_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.env_file.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.read_env_file(), {"GUILDOPS_JOB_TOKEN": secret["GUILDOPS_JOB_TOKEN"], "GUILDOPS_JOB_DB_DSN": secret["GUILDOPS_JOB_DB_DSN"]})
        adds = [c for c in self.h.calls("vercel") if c["args"][:2] == ["env", "add"]]
        self.assertEqual({c["stdin"] for c in adds}, {secret["GUILDOPS_JOB_TOKEN"]})  # local and hosted share the token
        self.assertIn("written (mode 600, values not shown)", done.stdout)
        self.assertEqual([p.name for p in self.env_file.parent.iterdir()], ["remote-run.env"])  # no temp file left
        self.assert_hidden(done, [secret["GUILDOPS_JOB_TOKEN"], secret["GUILDOPS_JOB_DB_DSN"]])

    def test_local_env_keeps_the_face_url_and_fixes_a_world_readable_file(self):
        self.env_file.parent.mkdir(parents=True)
        self.env_file.write_text("GUILDOPS_DATABASE_URL=postgresql://guildops_app_login.x:p@h:6543/postgres\nGUILDOPS_JOB_TOKEN=old\n")
        self.env_file.chmod(0o644)
        self.assertEqual(self.h.run("", "--skip-model-key", "--local-env").returncode, 0)
        self.assertEqual(self.env_file.stat().st_mode & 0o777, 0o600)
        got = self.read_env_file()
        self.assertEqual(got["GUILDOPS_DATABASE_URL"], "postgresql://guildops_app_login.x:p@h:6543/postgres")
        self.assertEqual(got["GUILDOPS_JOB_TOKEN"], self.h.secret()["GUILDOPS_JOB_TOKEN"])
        self.assertEqual(sorted(got), ["GUILDOPS_DATABASE_URL", "GUILDOPS_JOB_DB_DSN", "GUILDOPS_JOB_TOKEN"])

    def test_an_env_file_inside_the_repo_that_git_does_not_ignore_is_refused_before_anything_changes(self):
        inside = ROOT / "product" / "remote-run-test.env"
        self.assertFalse(inside.exists())
        done = self.h.run("", "--skip-model-key", "--local-env", GUILDOPS_REMOTE_ENV_FILE=str(inside))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("not ignored by git", done.stderr)
        self.assertEqual(self.h.calls(), [])
        self.assertFalse(inside.exists())

    def test_a_symlinked_or_relative_env_file_is_refused_before_anything_changes(self):
        target = self.h.home / "elsewhere"
        target.write_text("")
        self.env_file.parent.mkdir(parents=True)
        self.env_file.symlink_to(target)
        for path in (str(self.env_file), "var/secrets/remote-run.env"):
            done = self.h.run("", "--skip-model-key", "--local-env", GUILDOPS_REMOTE_ENV_FILE=path)
            self.assertNotEqual(done.returncode, 0, path)
            self.assertEqual(self.h.calls(), [])
        self.assertEqual(target.read_text(), "")


LOCAL_DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")
PSQL = shutil.which("psql")


@unittest.skipUnless(LOCAL_DSN and PSQL, "needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-037) and psql")
class WireWorkerLocalPostgresTest(unittest.TestCase):
    """The role the script makes, on a real (local, throwaway) database: claims a job, cannot read the tables."""

    def setUp(self):
        url = urlparse(LOCAL_DSN)
        if url.hostname not in {"127.0.0.1", "localhost", "::1"}:
            self.fail("GUILDOPS_V07_LOCAL_DSN must be local")
        self.url = url
        self.h = Harness(extra_env={"FAKE_PSQL_DSN": LOCAL_DSN, "FAKE_PSQL": PSQL})

    def tearDown(self):
        self.admin("do $$ begin if exists (select 1 from pg_roles where rolname = 'guildops_worker_login') then "
                   "execute 'drop owned by guildops_worker_login'; end if; end $$; drop role if exists guildops_worker_login;")
        self.h.close()

    def admin(self, sql: str) -> subprocess.CompletedProcess:
        return subprocess.run([PSQL, "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", LOCAL_DSN, "-c", sql], capture_output=True, text=True)

    def as_worker(self, password: str, sql: str) -> subprocess.CompletedProcess:
        u = self.url
        return subprocess.run([PSQL, "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-h", u.hostname, "-p", str(u.port or 5432),
                               "-U", "guildops_worker_login", "-d", u.path.lstrip("/"), "-c", sql],
                              capture_output=True, text=True, env={**os.environ, "PGPASSWORD": password})

    def password(self) -> str:
        return self.h.secret()["GUILDOPS_JOB_DB_DSN"].split(":")[2].split("@")[0]

    def test_the_login_role_can_claim_but_cannot_read_tables(self):
        done = self.h.run()
        self.assertEqual(done.returncode, 0, done.stderr)
        password = self.password()
        claim = self.as_worker(password, "begin; select count(*) from guildops_v07.ingest_claim_job('wire-test'); rollback;")
        self.assertEqual(claim.returncode, 0, claim.stderr)
        for table in ("ingest_files", "ingest_jobs", "guilds"):
            read = self.as_worker(password, f"select count(*) from guildops_v07.{table};")
            self.assertNotEqual(read.returncode, 0, table)
            self.assertIn("permission denied", read.stderr)
        self.assertEqual(self.as_worker(password, "select current_user;").stdout.strip(), "guildops_worker_login")  # no role switch needed

    def test_the_job_store_runs_as_the_login_role_without_a_role_switch(self):
        sys.path.insert(0, str(ROOT / "ax-agent"))
        from jobserver.pgstore import DbError, PostgresJobStore, PsqlRunner

        self.assertEqual(self.h.run().returncode, 0)
        u = self.url
        dsn = f"postgresql://guildops_worker_login:{self.password()}@{u.hostname}:{u.port or 5432}{u.path}"
        store = PostgresJobStore(PsqlRunner(dsn, local_only=True, psql=PSQL), "wire-test")
        self.assertIsNone(store.get("00000000-0000-0000-0000-000000000000"))  # a 030 function, one psql call
        with self.assertRaises(DbError):
            store.db.rows("select coalesce(json_agg(t), '[]') from (select id from guildops_v07.ingest_files limit 1) t")

    def test_rerun_rotates_the_password(self):
        self.assertEqual(self.h.run().returncode, 0)
        old = self.password()
        self.assertEqual(self.h.run().returncode, 0)
        new = self.password()
        self.assertEqual(self.as_worker(new, "select 1;").returncode, 0)
        refused = self.as_worker(old, "select 1;")
        if refused.returncode == 0:
            self.skipTest("this local Postgres trusts every login (no password check)")
        self.assertIn("password authentication failed", refused.stderr)

    def test_extra_table_access_makes_the_script_fail(self):
        self.assertEqual(self.h.run().returncode, 0)
        self.assertEqual(self.admin("grant select on guildops_v07.ingest_files to guildops_worker_login;").returncode, 0)
        try:
            done = self.h.run()
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("database role guildops_worker_login: failed", done.stderr)
            self.assertEqual(self.h.leftovers(), [])
        finally:
            self.admin("revoke select on guildops_v07.ingest_files from guildops_worker_login;")


if __name__ == "__main__":
    unittest.main()
