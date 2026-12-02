"""The work server on Modal: what can be proven without Modal and without a deploy.

Modal is not installed here and nothing is deployed. These tests check: the module imports without Modal; the deploy
configuration is what D90 asked for (one container, a Volume for the work folder, a named secret and no secret value, a
region near Singapore, the model pointer step left off); the container refuses to start without its secret keys (names
only in the message); `build(modal)` hands Modal exactly that configuration (a recording stand-in for Modal); the
persist hooks (a Volume commit after a finished job and after a successful write request) fire and never break an
answer; and the files the image mounts are enough to start the server and run a job (a copy of only those files is
started in a subprocess, with a real synthetic workbook).

Bad cases that must fail: a secret value in the module, a second container, a work folder outside the Volume, a start
without a secret key, a failed or read request that commits, a failing commit that breaks a response, a worker that dies on
a store error, and a mount list that misses a file the server imports.

2026-12-02 (a Zeus-size real sheet never finished on Modal: the graph ran inside the wake request on the default CPU and
the container went down at the 900 s request limit mid-`implement`). Bad cases that must fail now: a job function with
no explicit cpu/memory or a short timeout, a graph run inside the wake request on Modal, a web container that also runs
jobs, a stale window not longer than the job timeout (a live job requeued under itself), a face whose stale window
differs from the server's, a job function that does not persist the work folder or does not hand on the next job.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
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
    from fastapi.testclient import TestClient
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver import modal_app  # noqa: E402
from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver import worker as worker_mod  # noqa: E402
from jobserver.worker import Settings, Worker  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

TOKEN = "synthetic-token"
SECRETS = {"GUILDOPS_JOB_TOKEN": "a", "GUILDOPS_JOB_DB_DSN": "b", "ANTHROPIC_API_KEY": "c"}


class ModalConfigTest(unittest.TestCase):
    def test_the_module_imports_without_modal_and_defines_no_app_then(self):
        self.assertIsNone(modal_app._modal)
        self.assertFalse(hasattr(modal_app, "serve"))

    def test_the_deploy_config_is_one_container_with_the_work_folder_on_a_volume(self):
        cfg = modal_app.deploy_config({})
        self.assertEqual((cfg["max_containers"], cfg["min_containers"]), (1, 0))  # one writer for the per-guild files; off when idle
        self.assertEqual((cfg["mount_path"], cfg["volume"], cfg["secret"], cfg["region"]), ("/data", "guildops-ax-agent-work", "guildops-ax-agent", "ap-southeast"))
        self.assertGreaterEqual(cfg["timeout"], 600)
        for key in ("GUILDOPS_PIPELINE_WORK_DIR", "GUILDOPS_PIPELINE_MODEL_CACHE", "GUILDOPS_PIPELINE_REVIEW_STORE", "GUILDOPS_UPLOAD_ROOT"):
            self.assertTrue(cfg["env"][key].startswith("/data/"), key)  # nothing the server keeps lives outside the Volume
        self.assertIn("postgresql-client", cfg["apt"])
        self.assertEqual(modal_app.deploy_config({"GUILDOPS_MODAL_REGION": ""})["region"], None)
        self.assertEqual(modal_app.deploy_config({"GUILDOPS_MODAL_REGION": "us-east"})["region"], "us-east")
        self.assertEqual(modal_app.deploy_config({"GUILDOPS_MODAL_MIN_CONTAINERS": "1"})["min_containers"], 1)

    def test_the_module_holds_no_secret_value_and_leaves_the_model_pointer_step_off(self):
        text = (HERE / "modal_app.py").read_text(encoding="utf-8")
        for pattern in (r"sk-ant", r"postgres(ql)?://", r"eyJ[A-Za-z0-9_-]{20,}", r"password\s*="):
            self.assertIsNone(re.search(pattern, text), pattern)
        self.assertNotIn("GUILDOPS_RATE_HYPOTHESIS", modal_app.image_env())
        self.assertEqual(modal_app.image_env()["GUILDOPS_JOB_RUNNER"], "modal")  # log lines and job rows say a job ran on Modal
        self.assertEqual(modal_app.REQUIRED_SECRET_KEYS, ("GUILDOPS_JOB_TOKEN", "GUILDOPS_JOB_DB_DSN", "ANTHROPIC_API_KEY"))

    def test_the_container_will_not_start_without_its_secret_keys_and_names_them_without_values(self):
        self.assertEqual(modal_app.startup_problems(SECRETS), [])
        for key in SECRETS:
            problems = modal_app.startup_problems({k: v for k, v in SECRETS.items() if k != key})
            self.assertEqual(problems, [f"missing_secret:{key}"])
        self.assertEqual(len(modal_app.startup_problems({})), 3)
        self.assertEqual(modal_app.startup_problems({**SECRETS, "ANTHROPIC_API_KEY": "", "GUILDOPS_PIPELINE_MODEL": "none"}), [])
        with self.assertRaises(RuntimeError) as raised:
            modal_app.make_asgi(env={"GUILDOPS_JOB_TOKEN": "x" * 12})
        self.assertNotIn("x" * 12, str(raised.exception))

    def test_a_no_model_deploy_bakes_none_into_the_image_and_starts_without_the_api_key(self):
        api = modal_app.deploy_config({})
        self.assertEqual((api["model"], api["env"]["GUILDOPS_PIPELINE_MODEL"]), ("api", "api"))  # the default still needs the key
        two_keys = {k: v for k, v in SECRETS.items() if k != "ANTHROPIC_API_KEY"}
        self.assertEqual(modal_app.startup_problems({**two_keys, **api["env"]}), ["missing_secret:ANTHROPIC_API_KEY"])
        off = modal_app.deploy_config({"GUILDOPS_MODAL_PIPELINE_MODEL": "none"})
        self.assertEqual((off["model"], off["env"]["GUILDOPS_PIPELINE_MODEL"]), ("none", "none"))
        self.assertEqual(modal_app.startup_problems({**two_keys, **off["env"]}), [])  # the secret of --skip-model-key is enough
        self.assertEqual(modal_app.startup_problems(off["env"]), ["missing_secret:GUILDOPS_JOB_TOKEN", "missing_secret:GUILDOPS_JOB_DB_DSN"])
        self.assertEqual(modal_app.deploy_config({"GUILDOPS_MODAL_PIPELINE_MODEL": ""})["model"], "api")
        for bad in ("local", "cache", "API", "none;rm"):  # claude -p cannot run on Modal; nothing else is a deploy model
            with self.assertRaises(ValueError):
                modal_app.deploy_config({"GUILDOPS_MODAL_PIPELINE_MODEL": bad})
        fake = mock.MagicMock()
        modal_app.build(fake, env={"GUILDOPS_MODAL_PIPELINE_MODEL": "none"})
        image = fake.Image.debian_slim.return_value.apt_install.return_value.pip_install_from_requirements.return_value
        self.assertEqual(image.env.call_args.args[0]["GUILDOPS_PIPELINE_MODEL"], "none")

    def test_the_deploy_script_passes_no_model_only_on_request(self):
        tmp = Path(tempfile.mkdtemp(prefix="ax-modal-cli-"))
        try:
            fake = tmp / "modal"
            fake.write_text(f"#!{sys.executable}\nimport json, os, sys\nprint(json.dumps({{'args': sys.argv[1:], 'model': os.environ.get('GUILDOPS_MODAL_PIPELINE_MODEL')}}))\n")
            fake.chmod(0o755)
            env = {"PATH": f"{tmp}:/usr/bin:/bin", "HOME": str(tmp)}
            script = str(ROOT / "product" / "bin" / "guildops-modal")
            plain = subprocess.run([script, "deploy"], env=env, capture_output=True, text=True, timeout=30)
            off = subprocess.run([script, "deploy", "--no-model"], env=env, capture_output=True, text=True, timeout=30)
            bad = subprocess.run([script, "deploy", "--nope"], env=env, capture_output=True, text=True, timeout=30)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertEqual(json.loads(plain.stdout), {"args": ["deploy", str(HERE / "modal_app.py")], "model": "api"})
        self.assertEqual(off.returncode, 0, off.stderr)
        self.assertEqual(json.loads(off.stdout), {"args": ["deploy", str(HERE / "modal_app.py")], "model": "none"})
        self.assertNotEqual(bad.returncode, 0)

    def test_build_hands_modal_exactly_the_config_and_decorates_one_web_function(self):
        fake = mock.MagicMock()
        modal_app.build(fake, env={})
        fake.App.assert_called_once_with("guildops-ax-agent")
        fake.Secret.from_name.assert_called_once_with("guildops-ax-agent")
        fake.Volume.from_name.assert_called_once_with("guildops-ax-agent-work", create_if_missing=True)
        fake.Image.debian_slim.assert_called_once_with(python_version=modal_app.PYTHON_VERSION)
        options = fake.App.return_value.function.call_args.kwargs  # the web function (defined second)
        self.assertEqual((options["max_containers"], options["min_containers"], options["region"], options["timeout"]), (1, 0, "ap-southeast", modal_app.REQUEST_TIMEOUT_SECONDS))
        self.assertEqual((options["cpu"], options["memory"]), (modal_app.WEB_CPU, modal_app.WEB_MEMORY_MB))
        self.assertEqual(list(options["volumes"]), ["/data"])
        self.assertEqual(options["secrets"], [fake.Secret.from_name.return_value])
        fake.asgi_app.assert_called_once_with()
        fake.concurrent.assert_called_once_with(max_inputs=modal_app.MAX_INPUTS)
        web_fn = fake.asgi_app.return_value.call_args.args[0]
        self.assertEqual(web_fn.__qualname__, "serve")  # Modal refuses a function whose name has <locals> (first deploy, 2026-11-30)
        modal_app.build(fake2 := mock.MagicMock(), env={"GUILDOPS_MODAL_REGION": ""})
        self.assertNotIn("region", fake2.App.return_value.function.call_args.kwargs)

    def test_the_job_function_has_its_own_cpu_memory_and_a_timeout_far_longer_than_a_request(self):
        # 2026-12-02: no cpu/memory meant Modal's small default share, and the run lived inside a 900 s request
        cfg = modal_app.deploy_config({})
        job = cfg["job"]
        self.assertGreaterEqual(job["timeout"], 3600)
        self.assertGreater(job["timeout"], cfg["timeout"])  # longer than any web request
        self.assertGreaterEqual(job["cpu"], 2.0)
        self.assertGreaterEqual(job["memory"], 4096)
        self.assertEqual((job["max_containers"], job["min_containers"], job["retries"]), (1, 0, 0))  # one job at a time; no double run
        self.assertIsInstance(cfg["cpu"], float)
        self.assertGreaterEqual(cfg["memory"], 1024)
        fake = mock.MagicMock()
        _app, _web, job_fn = modal_app.build(fake, env={})
        calls = fake.App.return_value.function.call_args_list
        self.assertEqual(len(calls), 2)  # the job function and the web function, nothing else
        job_options, web_options = calls[0].kwargs, calls[1].kwargs
        for key in ("timeout", "cpu", "memory", "max_containers", "min_containers", "scaledown_window", "retries"):
            self.assertEqual(job_options[key], job[key], key)
        self.assertEqual(job_options["image"], web_options["image"])  # the same image, secret, Volume and region
        self.assertEqual(job_options["secrets"], web_options["secrets"])
        self.assertEqual(job_options["volumes"], web_options["volumes"])
        self.assertEqual(job_options["region"], web_options["region"])
        decorated = fake.App.return_value.function.return_value.call_args_list[0].args[0]
        self.assertEqual(decorated.__qualname__, "run_job")  # module-level name Modal can import
        self.assertIs(job_fn, fake.App.return_value.function.return_value.return_value)

    def test_the_stale_window_is_longer_than_the_job_timeout_and_configurable(self):
        cfg = modal_app.deploy_config({})
        self.assertGreater(cfg["stale_minutes"] * 60, cfg["job"]["timeout"])
        self.assertEqual(cfg["env"]["GUILDOPS_JOB_STALE_MINUTES"], str(cfg["stale_minutes"]))
        self.assertEqual(modal_app.deploy_config({"GUILDOPS_JOB_STALE_MINUTES": "90"})["env"]["GUILDOPS_JOB_STALE_MINUTES"], "90")
        for bad in ("60", "10", "1"):  # not longer than the 60 min job: a live job would be requeued under itself
            with self.assertRaises(ValueError):
                modal_app.deploy_config({"GUILDOPS_JOB_STALE_MINUTES": bad})
        self.assertEqual(Settings().stale_minutes, worker_mod.STALE_MINUTES)
        self.assertGreater(worker_mod.STALE_MINUTES * 60, modal_app.JOB_TIMEOUT_SECONDS)
        self.assertEqual(modal_app.DEFAULT_STALE_MINUTES, worker_mod.STALE_MINUTES)
        from jobserver.app import settings_from_env

        with mock.patch.dict(os.environ, {"GUILDOPS_JOB_STALE_MINUTES": "95"}):
            self.assertEqual(settings_from_env().stale_minutes, 95)

    def test_the_face_says_a_job_is_stale_after_the_same_window_the_server_requeues_by(self):
        text = (ROOT / "product" / "face" / "lib" / "jobs" / "db-view.js").read_text(encoding="utf-8")
        found = re.search(r"export const JOB_STALE_MINUTES = (\d+);", text)
        self.assertIsNotNone(found)
        self.assertEqual(int(found.group(1)), worker_mod.STALE_MINUTES)
        source = (HERE / "modal_app.py").read_text(encoding="utf-8")
        self.assertIn(f"DEFAULT_STALE_MINUTES = {worker_mod.STALE_MINUTES}", source)  # the fallback without the requirements

    def test_the_job_function_persists_and_hands_on_the_next_job_only_after_it_ran_one(self):
        fake = mock.MagicMock()
        modal_app.build(fake, env={})
        decorator = fake.App.return_value.function.return_value
        run_job = decorator.call_args_list[0].args[0]
        spawned = decorator.return_value.spawn
        volume = fake.Volume.from_name.return_value
        with mock.patch.object(modal_app, "run_one", return_value={"status": "confirmed", "fail_code": ""}) as one:
            self.assertEqual(run_job(), {"status": "confirmed", "fail_code": ""})
        self.assertEqual(one.call_args.kwargs, {"commit": volume.commit, "refresh": volume.reload})
        self.assertEqual(spawned.call_count, 1)  # the next queued job gets its own call
        with mock.patch.object(modal_app, "run_one", return_value=None):
            self.assertIsNone(run_job())
        self.assertEqual(spawned.call_count, 1)  # an empty queue ends the chain
        # the web function hands the queue to the job function and reloads the Volume before guild-file requests
        web_fn = fake.asgi_app.return_value.call_args.args[0]
        with mock.patch.object(modal_app, "make_asgi") as make:
            web_fn()
        kwargs = make.call_args.kwargs
        self.assertIs(kwargs["refresh"], volume.reload)
        kwargs["dispatch"]()
        self.assertEqual(spawned.call_count, 2)

    def test_the_repo_root_is_the_checkout_on_deploy_and_app_inside_the_container(self):
        self.assertEqual(modal_app.repo_root(HERE / "modal_app.py"), ROOT)
        self.assertEqual(modal_app.repo_root(Path("/root/modal_app.py")), Path("/app"))  # first deploy failed with IndexError here

    def test_every_mounted_path_exists_in_the_repo(self):
        for source, target in modal_app.MOUNTS:
            self.assertTrue((ROOT / source).exists(), source)
            self.assertTrue(target.startswith("/app/"), target)

    def test_the_files_the_worker_reads_outside_its_folders_are_mounted(self):
        # 2026-12-01 preview: the binding store failed on Modal with FileNotFoundError (screen-map.json not in the image)
        from product.service import binding_view

        mounted = [ROOT / source for source, _ in modal_app.MOUNTS]
        for needed in (binding_view.SCREEN_MAP,):
            covered = any(needed == m or m in needed.parents for m in mounted)
            self.assertTrue(covered, f"{needed.relative_to(ROOT)} is read by the worker but not mounted on Modal")


class PersistHooksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ax-modal-"))
        self.uploads = self.tmp / "uploads"
        self.uploads.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client(self, commit):
        settings = Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=self.tmp / "work", model_cache_dir=self.tmp / "c", review_store=self.tmp / "r", model="none")
        app = create_app(settings, SqliteJobStore(self.tmp / "jobs.sqlite"), on_change=commit)
        return TestClient(app)

    def test_a_successful_write_commits_and_a_read_a_health_check_or_a_refusal_does_not(self):
        calls = []
        client = self.client(lambda: calls.append(1))
        headers = {"x-job-token": TOKEN}
        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/policy/nobody", headers=headers).status_code, 404)
        self.assertEqual(client.post("/jobs", json={"guild": "g", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"}).status_code, 401)
        self.assertEqual(client.post("/jobs", headers=headers, json={"guild": "g", "game": "other", "workbook_ref": "a.xlsx", "actor": "a"}).status_code, 400)
        self.assertEqual(calls, [])
        ok = client.post("/jobs", headers=headers, json={"guild": "g", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(ok.status_code, 202)
        self.assertEqual(calls, [1])

    def test_a_commit_that_fails_never_breaks_the_answer(self):
        def broken():
            raise OSError("volume gone")

        client = self.client(broken)
        got = client.post("/jobs", headers={"x-job-token": TOKEN}, json={"guild": "g", "game": "zeus", "workbook_ref": "a.xlsx", "actor": "a"})
        self.assertEqual(got.status_code, 202)

    def test_the_worker_commits_after_a_job_and_survives_a_store_that_fails_once(self):
        class FlakyStore(SqliteJobStore):
            failed = False

            def claim(self, runner=None):
                if not FlakyStore.failed:
                    FlakyStore.failed = True
                    raise OSError("pooler hiccup")
                return super().claim(runner)

        store = FlakyStore(self.tmp / "flaky.sqlite")
        settings = Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=self.tmp / "w2", model_cache_dir=self.tmp / "c2", review_store=self.tmp / "r2", model="none", poll_seconds=0.05)
        store.put(guild="g", game="zeus", workbook_ref=str(self.uploads / "missing.xlsx"), actor="a")
        committed = []
        worker = Worker(store, settings, after_job=lambda: committed.append(1))
        worker.start()
        for _ in range(100):
            if committed:
                break
            time.sleep(0.05)
        alive = worker.is_alive()
        worker.stop()
        self.assertEqual(committed, [1])
        self.assertTrue(alive)  # the store error of the first poll did not end the worker


class JobOutsideTheRequestTest(unittest.TestCase):
    """On Modal the wake answers at once and the graph runs in the job function (2026-12-02)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ax-modal-job-"))
        self.uploads = self.tmp / "uploads"
        self.uploads.mkdir()
        self.book = self.uploads / "book.xlsx"
        write_xlsx(self.book, [{"name": "SynthXYZ", "cells": [
            {"r": "A1", "t": "str", "v": "분배"}, {"r": "A2", "v": "10"}, {"r": "A3", "v": "20"},
            {"r": "B2", "f": "SUM(A2:A3)", "v": "30"}, {"r": "C2", "f": "TRUNC(B2/3)", "v": "10"}]}])
        self.env = {
            "GUILDOPS_JOB_TOKEN": TOKEN, "GUILDOPS_PIPELINE_MODEL": "none",
            "GUILDOPS_PIPELINE_WORK_DIR": str(self.tmp / "work"), "GUILDOPS_PIPELINE_MODEL_CACHE": str(self.tmp / "mc"),
            "GUILDOPS_PIPELINE_REVIEW_STORE": str(self.tmp / "rs"), "GUILDOPS_UPLOAD_ROOT": str(self.uploads),
        }
        self.secret = {**self.env, "GUILDOPS_JOB_DB_DSN": "unused-here"}  # the store is SQLite: os.environ has no DSN

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_long_job_is_not_run_inside_the_wake_request_on_modal(self):
        dispatched = []
        started = []

        def slow_pipeline(*_args, **_kwargs):  # a run far longer than any request may last
            started.append(1)
            time.sleep(30)
            return {"status": "confirmed"}

        with mock.patch.dict(os.environ, self.env, clear=False), mock.patch.object(worker_mod, "run_pipeline", slow_pipeline):
            os.environ.pop("GUILDOPS_JOB_DB_DSN", None)
            app = modal_app.make_asgi(commit=lambda: None, env=self.secret, dispatch=lambda: dispatched.append(1), refresh=lambda: None)
            self.assertFalse(hasattr(app.state, "worker"))  # no job thread in the web container
            client = TestClient(app)
            h = {"x-job-token": TOKEN}
            put = client.post("/jobs", headers=h, json={"guild": "synth-guild", "game": "zeus", "workbook_ref": str(self.book), "actor": "a"})
            began = time.monotonic()
            woke = client.post("/jobs/wake", headers=h)
            took = time.monotonic() - began
            job = client.get("/jobs/" + put.json()["job_id"], headers=h).json()
        self.assertEqual(woke.status_code, 200)
        self.assertLess(took, 5.0)
        self.assertEqual(woke.json()["ran"], [])
        self.assertTrue(woke.json()["dispatched"])
        self.assertEqual(dispatched, [1])
        self.assertEqual(started, [])  # the graph never started inside the request
        self.assertEqual(job["status"], "queued")  # it waits for the job function

    def test_a_dispatch_that_fails_answers_503_and_the_job_stays_queued(self):
        def broken():
            raise RuntimeError("spawn refused")

        with mock.patch.dict(os.environ, self.env, clear=False):
            os.environ.pop("GUILDOPS_JOB_DB_DSN", None)
            client = TestClient(modal_app.make_asgi(env=self.secret, dispatch=broken))
            h = {"x-job-token": TOKEN}
            put = client.post("/jobs", headers=h, json={"guild": "synth-guild", "game": "zeus", "workbook_ref": str(self.book), "actor": "a"})
            woke = client.post("/jobs/wake", headers=h)
            job = client.get("/jobs/" + put.json()["job_id"], headers=h).json()
        self.assertEqual((woke.status_code, woke.json()["detail"]), (503, "dispatch_failed"))
        self.assertEqual(job["status"], "queued")

    def test_the_web_function_reloads_the_volume_before_guild_file_requests_only(self):
        reloads = []
        with mock.patch.dict(os.environ, self.env, clear=False):
            os.environ.pop("GUILDOPS_JOB_DB_DSN", None)
            client = TestClient(modal_app.make_asgi(env=self.secret, dispatch=lambda: None, refresh=lambda: reloads.append(1)))
            h = {"x-job-token": TOKEN}
            client.get("/health")
            client.get("/jobs/00000000-0000-0000-0000-000000000000", headers=h)
            self.assertEqual(reloads, [])
            self.assertEqual(client.get("/records/layout/synth-guild", headers=h).status_code, 404)
            self.assertEqual(client.get("/policy/synth-guild", headers=h).status_code, 404)
            self.assertEqual(len(reloads), 2)
            client2 = TestClient(modal_app.make_asgi(env=self.secret, dispatch=lambda: None, refresh=lambda: (_ for _ in ()).throw(OSError("open file"))))
            self.assertEqual(client2.get("/policy/synth-guild", headers=h).status_code, 404)  # a failed reload never breaks the answer

    def test_the_job_function_runs_one_queued_job_and_persists_the_work_folder(self):
        from jobserver.store import SqliteJobStore

        with mock.patch.dict(os.environ, self.env, clear=False):
            os.environ.pop("GUILDOPS_JOB_DB_DSN", None)
            store = SqliteJobStore(self.tmp / "work" / "jobs.sqlite")
            job_id = store.put(guild="synth-guild", game="zeus", workbook_ref=str(self.book), actor="a")
            commits, reloads = [], []
            out = modal_app.run_one(commit=lambda: commits.append(1), refresh=lambda: reloads.append(1), env=self.secret)
            again = modal_app.run_one(commit=lambda: commits.append(1), refresh=lambda: reloads.append(1), env=self.secret)
        self.assertIn(out["status"], {"confirmed", "needs_review"}, out)
        self.assertIsNone(again)  # nothing queued: the chain of calls ends
        # 064: the reload comes right after a claim (never before it), the commit after a job only
        self.assertEqual((len(commits), len(reloads)), (1, 1))
        self.assertEqual(store.get(job_id)["status"], out["status"])

    def test_a_running_job_is_requeued_only_after_the_stale_window_not_while_it_may_still_run(self):
        from datetime import datetime, timedelta, timezone

        from jobserver.store import SqliteJobStore

        store = SqliteJobStore(self.tmp / "stale.sqlite")
        job_id = store.put(guild="g", game="zeus", workbook_ref=str(self.book), actor="a")
        self.assertEqual(store.claim()["id"], job_id)

        def age(minutes):
            at = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
            with store.lock, store._conn() as conn:
                conn.execute("UPDATE ingest_jobs SET updated_at = ? WHERE id = ?", (at, job_id))

        settings = Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=self.tmp / "w", model_cache_dir=self.tmp / "c",
                            review_store=self.tmp / "r", model="none")
        client = TestClient(create_app(settings, store, dispatch=lambda: None))
        h = {"x-job-token": TOKEN}
        age(modal_app.JOB_TIMEOUT_SECONDS // 60 - 1)  # a job still inside its timeout, between two steps
        self.assertEqual(client.post("/jobs/wake", headers=h).json()["requeued"], 0)
        self.assertEqual(store.get(job_id)["status"], "running")
        age(worker_mod.STALE_MINUTES + 1)  # past the window: its container is gone
        self.assertEqual(client.post("/jobs/wake", headers=h).json()["requeued"], 1)
        self.assertEqual(store.get(job_id)["status"], "queued")


class MountedFilesTest(unittest.TestCase):
    """Start the server from a copy of only the mounted files and run one job through the graph."""

    def test_the_mounted_files_are_enough_to_start_the_server_and_run_a_job(self):
        tmp = Path(tempfile.mkdtemp(prefix="ax-modal-image-"))
        try:
            tree = tmp / "app"
            ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.sqlite", ".DS_Store")
            for source, target in modal_app.MOUNTS:
                dest = tree / Path(target).relative_to(modal_app.APP_ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if (ROOT / source).is_dir():
                    shutil.copytree(ROOT / source, dest, ignore=ignore)
                else:
                    shutil.copy(ROOT / source, dest)
            uploads = tmp / "data" / "uploads"
            uploads.mkdir(parents=True)
            book = uploads / "book.xlsx"
            write_xlsx(book, [{"name": "SynthXYZ", "cells": [
                {"r": "A1", "t": "str", "v": "분배"}, {"r": "A2", "v": "10"}, {"r": "A3", "v": "20"},
                {"r": "B2", "f": "SUM(A2:A3)", "v": "30"}, {"r": "C2", "f": "TRUNC(B2/3)", "v": "10"}]}])
            script = tmp / "start.py"
            script.write_text(
                "import json, sys, time\n"
                "from fastapi.testclient import TestClient\n"
                "from jobserver import modal_app\n"
                "commits = []\n"
                "secret = {'GUILDOPS_JOB_TOKEN': 't', 'GUILDOPS_JOB_DB_DSN': 'unused', 'ANTHROPIC_API_KEY': 'unused', 'GUILDOPS_PIPELINE_MODEL': 'none'}\n"
                "app = modal_app.make_asgi(commit=lambda: commits.append(1), env=secret)\n"
                "client = TestClient(app)\n"
                "h = {'x-job-token': 't'}\n"
                "out = {'health': client.get('/health').json()}\n"
                "put = client.post('/jobs', headers=h, json={'guild': 'synth-guild', 'game': 'zeus', 'workbook_ref': sys.argv[1], 'actor': 'a'})\n"
                "out['put'] = put.status_code\n"
                "for _ in range(600):\n"
                "    job = client.get('/jobs/' + put.json()['job_id'], headers=h).json()\n"
                "    if job['status'] not in ('queued', 'running'):\n"
                "        break\n"
                "    time.sleep(0.1)\n"
                "out['status'] = job['status']\n"
                "out['fail_code'] = job.get('fail_code')\n"
                "time.sleep(0.3)\n"
                "out['commits'] = len(commits)\n"
                "app.state.worker.stop()\n"
                "print(json.dumps(out))\n",
                encoding="utf-8",
            )
            env = {
                "PATH": os.environ.get("PATH", ""), "HOME": str(tmp),
                "PYTHONPATH": f"{tree / 'ax-agent'}{os.pathsep}{tree}",
                "GUILDOPS_JOB_TOKEN": "t", "GUILDOPS_PIPELINE_MODEL": "none", "GUILDOPS_WORKER_POLL_SECONDS": "1",
                "GUILDOPS_PIPELINE_WORK_DIR": str(tmp / "data" / "pipeline"), "GUILDOPS_PIPELINE_MODEL_CACHE": str(tmp / "data" / "mc"),
                "GUILDOPS_PIPELINE_REVIEW_STORE": str(tmp / "data" / "rs"), "GUILDOPS_UPLOAD_ROOT": str(uploads),
            }
            done = subprocess.run([sys.executable, str(script), str(book)], cwd=tree, env=env, capture_output=True, text=True, timeout=240)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            out = json.loads(done.stdout.strip().splitlines()[-1])
            self.assertEqual(out["health"], {"ok": True})
            self.assertEqual(out["put"], 202)
            self.assertIn(out["status"], {"confirmed", "needs_review"}, out)
            self.assertGreaterEqual(out["commits"], 2)  # the POST /jobs request and the finished job
            self.assertTrue(any((tmp / "data" / "pipeline").iterdir()))  # the work folder is the Volume path, not the repo
            self.assertFalse((tree / "var").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
