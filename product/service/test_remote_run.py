"""The model path without an API key: `guildops-wire-db --local-env`, the local env file and `guildops-remote-run`.

Runs the shipped scripts. The wire script gets fake `supabase` and `vercel` (the same recording fakes as
test_wire_worker); PATH holds only the fakes and the system folders and HOME is a temp folder, so no real CLI or login
is reachable. `guildops-remote-run` is copied with its siblings' places taken by recording stubs (a temp repo tree),
so it starts no real job server or face and never touches the real database.

Bad cases that must fail: a value in stdout/stderr, a local env file that is world-readable, inside the repo without
being ignored, or that loses the other script's keys; the runner starting anything when the file is missing, not mode
600, or points at a host other than the ax-guildops pooler, another project, or the wrong login role; a runner that
hands the worker DSN to the face or the face URL to the job server, or leaves a process (or its children) running after
Ctrl-C or after the other one exited.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from product.service.test_wire_worker import ALLOWED_REF, Harness

ROOT = Path(__file__).resolve().parents[2]
WIRE_DB = ROOT / "product" / "bin" / "guildops-wire-db"
LOCAL_ENV = ROOT / "product" / "bin" / "guildops-local-env"
REMOTE_RUN = ROOT / "product" / "bin" / "guildops-remote-run"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

POOLER = "aws-0-ap-southeast-1.pooler.supabase.com"
APP_PASS = "a1" * 24
WORKER_PASS = "b2" * 24
TOKEN = "c3" * 32
APP_URL = f"postgresql://guildops_app_login.{ALLOWED_REF}:{APP_PASS}@{POOLER}:6543/postgres"
WORKER_DSN = f"postgresql://guildops_worker_login.{ALLOWED_REF}:{WORKER_PASS}@{POOLER}:6543/postgres?sslmode=require"
VALUES = (APP_PASS, WORKER_PASS, TOKEN, APP_URL, WORKER_DSN)


class LocalEnvFileIgnoredTest(unittest.TestCase):
    def test_the_default_env_file_is_ignored_by_git_and_the_check_passes(self):
        done = subprocess.run([str(LOCAL_ENV), "path"], capture_output=True, text=True, env={"PATH": SYSTEM_PATH})
        self.assertEqual(done.stdout.strip(), str(ROOT / "var" / "secrets" / "remote-run.env"))
        ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", "var/secrets/remote-run.env"])
        self.assertEqual(ignored.returncode, 0, "var/secrets/remote-run.env must be ignored by git")
        check = subprocess.run([str(LOCAL_ENV), "check"], capture_output=True, text=True, env={"PATH": SYSTEM_PATH})
        self.assertEqual(check.returncode, 0, check.stderr)  # check changes nothing; the file is not opened

    def test_a_tracked_place_in_the_repo_is_refused(self):
        for rel in ("product/remote-run.env", "wiki/remote-run.env"):
            done = subprocess.run([str(LOCAL_ENV), "check"], capture_output=True, text=True,
                                  env={"PATH": SYSTEM_PATH, "GUILDOPS_REMOTE_ENV_FILE": str(ROOT / rel)})
            self.assertNotEqual(done.returncode, 0, rel)
            self.assertIn("not ignored by git", done.stderr)

    def test_write_refuses_keys_it_does_not_know_and_values_with_odd_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s" / "remote-run.env"
            env = {"PATH": SYSTEM_PATH, "GUILDOPS_REMOTE_ENV_FILE": str(path)}
            cases = ((["ANTHROPIC_API_KEY"], "ANTHROPIC_API_KEY=x\n"), (["GUILDOPS_JOB_TOKEN"], "GUILDOPS_JOB_DB_DSN=x\n"),
                     (["GUILDOPS_JOB_TOKEN"], "GUILDOPS_JOB_TOKEN=a b\n"), (["GUILDOPS_JOB_TOKEN"], "GUILDOPS_JOB_TOKEN=$(id)\n"),
                     (["GUILDOPS_JOB_TOKEN"], ""))
            for keys, stdin in cases:
                done = subprocess.run([str(LOCAL_ENV), "write", *keys], input=stdin, capture_output=True, text=True, env=env)
                self.assertNotEqual(done.returncode, 0, (keys, stdin))
                self.assertFalse(path.exists(), (keys, stdin))
                self.assertEqual(list(path.parent.glob(".remote-run.env.*")) if path.parent.exists() else [], [])


class WireDbHarness(Harness):
    def run(self, *args: str, **env) -> subprocess.CompletedProcess:
        return subprocess.run([str(WIRE_DB), *args], input="", capture_output=True, text=True, env={**self.env, **env}, timeout=60)


class WireDbLocalEnvTest(unittest.TestCase):
    def setUp(self):
        self.h = WireDbHarness()
        self.env_file = self.h.home / "secrets" / "remote-run.env"
        self.h.env["GUILDOPS_REMOTE_ENV_FILE"] = str(self.env_file)

    def tearDown(self):
        self.h.close()

    def url(self) -> str:
        adds = [c for c in self.h.calls("vercel") if c["args"][:2] == ["env", "add"]]
        self.assertEqual(len({c["stdin"] for c in adds}), 1)
        return adds[0]["stdin"]

    def test_local_env_writes_the_same_url_as_vercel_mode_600_and_prints_no_value(self):
        done = self.h.run("--local-env")
        self.assertEqual(done.returncode, 0, done.stderr)
        url = self.url()
        self.assertRegex(url, rf"^postgresql://guildops_app_login\.{ALLOWED_REF}:[0-9a-f]{{48}}@aws-0-test\.pooler\.example:6543/postgres$")
        self.assertEqual(self.env_file.read_text(), f"GUILDOPS_DATABASE_URL={url}\n")
        self.assertEqual(self.env_file.stat().st_mode & 0o777, 0o600)
        password = url.split(":")[2].split("@")[0]
        for value in (url, password):
            self.assertNotIn(value, done.stdout + done.stderr)
        self.assertEqual(self.h.leftovers(), [])  # the SQL temp file is gone

    def test_without_local_env_no_file_is_written(self):
        self.assertEqual(self.h.run().returncode, 0)
        self.assertFalse(self.env_file.exists())

    def test_local_env_keeps_the_worker_keys_and_fixes_a_world_readable_file(self):
        self.env_file.parent.mkdir(parents=True)
        self.env_file.write_text(f"GUILDOPS_JOB_TOKEN={TOKEN}\nGUILDOPS_JOB_DB_DSN={WORKER_DSN}\nGUILDOPS_DATABASE_URL=old\n")
        self.env_file.chmod(0o666)
        self.assertEqual(self.h.run("--local-env").returncode, 0)
        lines = dict(line.split("=", 1) for line in self.env_file.read_text().splitlines())
        self.assertEqual(lines, {"GUILDOPS_JOB_TOKEN": TOKEN, "GUILDOPS_JOB_DB_DSN": WORKER_DSN, "GUILDOPS_DATABASE_URL": self.url()})
        self.assertEqual(self.env_file.stat().st_mode & 0o777, 0o600)

    def test_a_place_in_the_repo_that_git_does_not_ignore_is_refused_before_anything_changes(self):
        inside = ROOT / "product" / "remote-run-test.env"
        done = self.h.run("--local-env", GUILDOPS_REMOTE_ENV_FILE=str(inside))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.h.calls(), [])
        self.assertFalse(inside.exists())

    def test_wrong_project_is_refused_and_a_failing_supabase_hides_the_password(self):
        other = WireDbHarness(ref="abcdefghijklmnopqrst")
        try:
            done = other.run("--local-env", GUILDOPS_REMOTE_ENV_FILE=str(self.env_file))
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(other.calls(), [])
        finally:
            other.close()
        done = self.h.run("--local-env", FAKE_FAIL="supabase")
        self.assertNotEqual(done.returncode, 0)
        sql = next(iter(self.h.calls("supabase")[0]["files"].values()))
        password = re.search(r"password '([0-9a-f]{48})'", sql).group(1)
        self.assertIn("[hidden]", done.stderr)
        self.assertNotIn(password, done.stdout + done.stderr)
        self.assertEqual(self.h.calls("vercel"), [])
        self.assertFalse(self.env_file.exists())
        self.assertEqual(self.h.leftovers(), [])


STUB = r'''#!{python}
import json, os, signal, subprocess, sys, time
name = os.path.basename(sys.argv[0])
child = subprocess.Popen(["sleep", "300"])  # a grandchild, like next dev's workers
keys = ("GUILDOPS_DATABASE_URL", "GUILDOPS_JOB_TOKEN", "GUILDOPS_JOB_DB_DSN", "GUILDOPS_JOB_URL", "GUILDOPS_FACE_BACKEND",
        "GUILDOPS_FACE_PORT", "GUILDOPS_PIPELINE_MODEL", "GUILDOPS_JOB_RUNNER", "ANTHROPIC_API_KEY")
rec = {{"args": sys.argv[1:], "pid": os.getpid(), "child": child.pid, "env": {{k: os.environ[k] for k in keys if k in os.environ}},
        "pgid": os.getpgid(0)}}
with open(os.path.join(os.environ["STUB_REC"], name + ".json"), "w") as fh:
    json.dump(rec, fh)
if os.environ.get("STUB_EXIT") == name:
    child.kill()
    sys.exit(3)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # like a server: exits on TERM, leaves its child to the group signal
while True:
    time.sleep(0.2)
'''


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def gone(pid: int, wait: float = 8.0) -> bool:
    end = time.time() + wait
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


class RemoteRunTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root, self.bin, self.rec, self.home = (base / n for n in ("repo", "bin", "rec", "home"))
        for folder in (self.root / "product" / "bin", self.root / ".venv" / "bin", self.root / "product" / "face" / "node_modules" / ".bin",
                       self.bin, self.rec, self.home):
            folder.mkdir(parents=True)
        shutil.copy(REMOTE_RUN, self.root / "product" / "bin" / "guildops-remote-run")
        for name in ("ax-pipeline", "guildops-face"):
            path = self.root / "product" / "bin" / name
            path.write_text(STUB.format(python=sys.executable))
            path.chmod(0o755)
        for path in (self.root / ".venv" / "bin" / "python", self.root / "product" / "face" / "node_modules" / ".bin" / "next",
                     self.bin / "psql", self.bin / "claude"):
            path.write_text("#!/bin/sh\nexit 0\n")
            path.chmod(0o755)
        self.script = self.root / "product" / "bin" / "guildops-remote-run"
        self.env_file = self.root / "var" / "secrets" / "remote-run.env"
        self.job_port, self.face_port = free_port(), free_port()
        self.env = {"PATH": f"{self.bin}:{SYSTEM_PATH}", "HOME": str(self.home), "STUB_REC": str(self.rec), "LANG": "C",
                    "GUILDOPS_REMOTE_JOB_PORT": str(self.job_port), "GUILDOPS_FACE_PORT": str(self.face_port),
                    "GUILDOPS_FACE_BACKEND": "fixture", "ANTHROPIC_API_KEY": "should-not-pass"}

    def tearDown(self):
        for rec in self.rec.glob("*.json"):  # never leave a stub behind, even when a test failed
            data = json.loads(rec.read_text())
            for pid in (data["pid"], data["child"]):
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        self._tmp.cleanup()

    def write_env(self, text: str | None = None, mode: int = 0o600):
        self.env_file.parent.mkdir(parents=True, exist_ok=True)
        self.env_file.write_text(text if text is not None else f"GUILDOPS_DATABASE_URL={APP_URL}\nGUILDOPS_JOB_TOKEN={TOKEN}\nGUILDOPS_JOB_DB_DSN={WORKER_DSN}\n")
        self.env_file.chmod(mode)

    def start(self, **env) -> subprocess.Popen:
        return subprocess.Popen([str(self.script)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env={**self.env, **env}, start_new_session=True)

    def wait_recs(self, names=("ax-pipeline", "guildops-face"), wait: float = 20.0) -> dict:
        end = time.time() + wait
        while time.time() < end:
            if all((self.rec / f"{n}.json").exists() for n in names):
                time.sleep(0.2)
                return {n: json.loads((self.rec / f"{n}.json").read_text()) for n in names}
            time.sleep(0.1)
        self.fail("stubs did not start")

    def refused(self, needle: str | None = None) -> subprocess.CompletedProcess:
        done = subprocess.run([str(self.script)], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=self.env, timeout=30)
        self.assertNotEqual(done.returncode, 0)
        if needle:
            self.assertIn(needle, done.stderr)
        self.assertEqual(list(self.rec.iterdir()), [])  # nothing was started
        for value in VALUES:
            self.assertNotIn(value, done.stdout + done.stderr)
        return done

    def test_starts_both_with_only_their_own_values_prints_two_urls_and_ctrl_c_stops_everything(self):
        self.write_env()
        proc = self.start()
        recs = self.wait_recs()
        job, face = recs["ax-pipeline"], recs["guildops-face"]
        self.assertEqual(job["args"], ["serve", "--host", "127.0.0.1", "--port", str(self.job_port)])
        # runner local on both sides (044): the face queues for this server, this server claims only those (and old rows)
        self.assertEqual(job["env"], {"GUILDOPS_JOB_TOKEN": TOKEN, "GUILDOPS_JOB_DB_DSN": WORKER_DSN, "GUILDOPS_PIPELINE_MODEL": "local",
                                      "GUILDOPS_JOB_RUNNER": "local"})
        self.assertEqual(face["args"], ["start"])  # a production build; next dev fails face_read with a 500
        self.assertEqual(face["env"], {"GUILDOPS_DATABASE_URL": APP_URL, "GUILDOPS_JOB_TOKEN": TOKEN, "GUILDOPS_JOB_URL": f"http://127.0.0.1:{self.job_port}",
                                       "GUILDOPS_FACE_BACKEND": "postgres", "GUILDOPS_FACE_PORT": str(self.face_port), "GUILDOPS_JOB_RUNNER": "local"})
        self.assertNotEqual(job["pgid"], face["pgid"])  # each in its own group, so a group signal reaches the grandchildren
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)
        self.assertIn(f"http://127.0.0.1:{self.job_port}", out)
        self.assertIn(f"http://127.0.0.1:{self.face_port}", out)
        for value in VALUES:
            self.assertNotIn(value, out + err)
        for pid in (job["pid"], job["child"], face["pid"], face["child"]):
            self.assertTrue(gone(pid), pid)
        for log in ("job.log", "face.log"):
            self.assertEqual((self.root / "var" / "remote-run" / log).stat().st_mode & 0o777, 0o600)

    def test_a_failed_face_build_starts_nothing(self):
        self.write_env()
        (self.root / "product" / "face" / "node_modules" / ".bin" / "next").write_text("#!/bin/sh\nexit 3\n")
        proc = self.start()
        out, err = proc.communicate(timeout=30)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("face build failed", err)
        self.assertEqual(list(self.rec.iterdir()), [])  # neither the job server nor the face was started

    def test_when_one_exits_the_other_is_stopped(self):
        self.write_env()
        proc = self.start(STUB_EXIT="guildops-face")
        recs = self.wait_recs()
        out, err = proc.communicate(timeout=30)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("the face exited", err)
        for pid in (recs["ax-pipeline"]["pid"], recs["ax-pipeline"]["child"]):
            self.assertTrue(gone(pid), pid)

    def test_a_missing_env_file_is_refused(self):
        self.refused("missing")

    def test_an_env_file_that_others_can_read_is_refused(self):
        for mode in (0o644, 0o640, 0o604, 0o700):
            self.write_env(mode=mode)
            self.refused("not 600")

    def test_a_symlinked_env_file_is_refused(self):
        real = self.home / "real.env"
        real.write_text(f"GUILDOPS_DATABASE_URL={APP_URL}\n")
        real.chmod(0o600)
        self.env_file.parent.mkdir(parents=True)
        self.env_file.symlink_to(real)
        self.refused("not a regular file")

    def test_a_host_other_than_the_ax_guildops_pooler_is_refused(self):
        bad_urls = (
            APP_URL.replace(POOLER, "db.hexctebqzssokukdgirt.supabase.co"),          # direct host, not the pooler
            APP_URL.replace(POOLER, "127.0.0.1"),
            APP_URL.replace(POOLER, "aws-0-x.pooler.supabase.com.evil.example"),
            APP_URL.replace(":6543/", ":5432/"),                                      # session pooler port
            APP_URL.replace(ALLOWED_REF, "abcdefghijklmnopqrst"),                     # another project
            APP_URL.replace("guildops_app_login", "guildops_worker_login"),           # wrong login for the face
            APP_URL.replace("guildops_app_login", "postgres"),
        )
        for bad in bad_urls:
            self.write_env(f"GUILDOPS_DATABASE_URL={bad}\nGUILDOPS_JOB_TOKEN={TOKEN}\nGUILDOPS_JOB_DB_DSN={WORKER_DSN}\n")
            done = self.refused("refusing")
            self.assertNotIn(bad, done.stderr)
        self.write_env(f"GUILDOPS_DATABASE_URL={APP_URL}\nGUILDOPS_JOB_TOKEN={TOKEN}\nGUILDOPS_JOB_DB_DSN={WORKER_DSN.replace(POOLER, 'db.example.com')}\n")
        self.refused("GUILDOPS_JOB_DB_DSN")

    def test_missing_extra_or_odd_lines_are_refused_without_echoing_them(self):
        cases = (
            (f"GUILDOPS_JOB_TOKEN={TOKEN}\nGUILDOPS_JOB_DB_DSN={WORKER_DSN}\n", "GUILDOPS_DATABASE_URL"),
            (f"GUILDOPS_DATABASE_URL={APP_URL}\n", "wire-worker"),
            (f"GUILDOPS_DATABASE_URL={APP_URL}\nGUILDOPS_JOB_TOKEN=short\nGUILDOPS_JOB_DB_DSN={WORKER_DSN}\n", "GUILDOPS_JOB_TOKEN"),
            (f"GUILDOPS_DATABASE_URL={APP_URL}\nGUILDOPS_JOB_TOKEN={TOKEN}\nGUILDOPS_JOB_DB_DSN={WORKER_DSN}\nANTHROPIC_API_KEY=x\n", "unexpected key"),
            (f"{WORKER_DSN}\nGUILDOPS_DATABASE_URL={APP_URL}\n", "not KEY=value"),
            (f"GUILDOPS_DATABASE_URL={APP_URL}\nGUILDOPS_DATABASE_URL={APP_URL}\n", "twice"),
        )
        for text, needle in cases:
            self.write_env(text)
            self.refused(needle)


if __name__ == "__main__":
    unittest.main()
