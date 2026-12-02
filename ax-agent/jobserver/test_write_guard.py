"""NEXT 0 (2026-12-02, SQL 064): a guild record write never races a sheet job of the same guild on the work folder.

Since #104 a sheet job runs in the Modal job function: it reloads the work folder (a Modal Volume), runs, and commits
at its end. The web function (`serve`) commits after every record write (`/records/calc`, `/records/restore`,
`/policy/apply`, `/policy/lift`, `/recalc`). Volume files are last-commit-wins, so a write answered `ok` while a job of
the same guild ran was lost at the job's commit (or the write's commit put an old calc store over the job's new one).

`FakeVolume` below is that model: each container has its own view, `reload` copies the committed state into it, and
`commit` copies the files the container changed since its reload over the committed ones (last commit wins per file).
Bad cases that must fail: a write answered 200 while a job of its guild runs; a write answered 200 when a job was
claimed or finished during it; a refused write leaving its bytes (or a new side file) in the container's view; the job
function reloading the Volume before its claim; a policy read held up by a running job. Synthetic bytes only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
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
    from fastapi.testclient import TestClient
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver import app as app_mod  # noqa: E402
from jobserver import modal_app  # noqa: E402
from jobserver import worker as worker_mod  # noqa: E402
from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings, process_next  # noqa: E402

TOKEN = "synthetic-test-token"
GUILD = "synth-guild"
H = {"x-job-token": TOKEN}


class FakeVolume:
    """A Modal Volume as two containers see it: per-container views, reload = take the committed state, commit = put the
    files this view changed since its reload over the committed ones (last commit wins per file)."""

    def __init__(self, root: Path):
        self.committed = root / "committed"
        self.committed.mkdir(parents=True)
        self.root = root
        self.seen: dict[str, dict[str, str]] = {}
        self.commits: list[str] = []

    def view(self, name: str) -> Path:
        return self.root / f"view-{name}"

    @staticmethod
    def _digests(folder: Path) -> dict[str, str]:
        return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}

    def reload(self, name: str) -> None:
        view = self.view(name)
        shutil.rmtree(view, ignore_errors=True)
        shutil.copytree(self.committed, view)
        self.seen[name] = self._digests(view)

    def commit(self, name: str) -> None:
        view = self.view(name)
        before = self.seen.get(name, {})
        for rel, digest in self._digests(view).items():
            if before.get(rel) != digest:
                target = self.committed / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(view / rel, target)
        self.seen[name] = self._digests(view)
        self.commits.append(name)

    def committed_bytes(self, rel: str) -> bytes:
        return (self.committed / rel).read_bytes()


def fake_record_write(settings_dir: Path, mid=None):
    """Stands in for record_layout.apply: appends a synthetic record line to the guild's calc store. `mid` runs between
    the write and the answer (a job function claiming or finishing a job meanwhile)."""

    def apply(work_dir, guild, actor, record, roster):
        db = Path(work_dir) / guild / "calc.sqlite"
        db.write_bytes(db.read_bytes() + b"|record")
        (Path(work_dir) / guild / "calc.sqlite-journal").write_bytes(b"side")
        if mid is not None:
            mid()
        return {"ok": True, "lines": [], "restore": []}

    return apply


class WriteGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ax-write-guard-"))
        self.volume = FakeVolume(self.tmp / "volume")
        guild = self.volume.committed / GUILD
        guild.mkdir()
        (guild / "calc.sqlite").write_bytes(b"calc-v1")
        (guild / "distribution_policy.json").write_text(json.dumps({"kind": "distribution_policy", "ratios": []}), encoding="utf-8")
        self.store = SqliteJobStore(self.tmp / "jobs.sqlite")  # the job queue is the database, not the Volume
        self.volume.reload("web")
        self.settings = Settings(token=TOKEN, work_dir=self.volume.view("web"), model_cache_dir=self.tmp / "c",
                                 review_store=self.tmp / "r", model="none", runner="modal")
        self.app = create_app(self.settings, self.store, on_change=lambda: self.volume.commit("web"),
                              dispatch=lambda: None, refresh=lambda: self.volume.reload("web"),
                              refresh_prefixes=modal_app.GUILD_FILE_ROUTES)
        self.client = TestClient(self.app)
        self.body = {"guild": GUILD, "record": {"group": "g1"}, "roster": [], "actor": "operator-1"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def job_claims_and_writes_its_sheet(self) -> str:
        """The job function: claim, reload (after the claim, 064), write the new sheet's calc store in its own view."""
        job = self.store.put(guild=GUILD, game="zeus", workbook_ref="synthetic.xlsx", actor="operator-1")
        self.assertEqual(self.store.claim(runner="modal")["id"], job)
        self.volume.reload("job")
        (self.volume.view("job") / GUILD / "calc.sqlite").write_bytes(b"calc-v2-from-the-new-sheet")
        return job

    def job_finishes(self, job: str) -> None:
        self.store.finish(job, {"status": "confirmed", "issues": []})
        self.volume.commit("job")

    def test_without_a_job_a_record_write_is_answered_and_committed(self):
        with mock.patch.object(app_mod.record_layout, "apply", fake_record_write(self.settings.work_dir)):
            got = self.client.post("/records/calc", headers=H, json=self.body)
        self.assertEqual(got.status_code, 200, got.text)
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v1|record")

    def test_a_record_write_while_a_job_of_the_guild_runs_is_refused_and_the_job_commit_keeps_its_store(self):
        """The bug: the write was answered 200 and committed, then the job's commit put its calc store over it (the face
        had made a draft from a record the work folder no longer had)."""
        job = self.job_claims_and_writes_its_sheet()
        with mock.patch.object(app_mod.record_layout, "apply", fake_record_write(self.settings.work_dir)):
            got = self.client.post("/records/calc", headers=H, json=self.body)
        self.assertEqual((got.status_code, got.json()["detail"]), (409, "job_running"))
        self.assertNotIn("web", self.volume.commits)  # nothing was committed for a refused write
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v1")
        self.job_finishes(job)
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v2-from-the-new-sheet")
        # after the job: the write goes through on the new store (the web reloads first)
        with mock.patch.object(app_mod.record_layout, "apply", fake_record_write(self.settings.work_dir)):
            again = self.client.post("/records/calc", headers=H, json=self.body)
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v2-from-the-new-sheet|record")

    def test_every_guild_write_route_is_refused_while_the_job_runs_and_reads_are_not(self):
        self.job_claims_and_writes_its_sheet()
        writes = [
            ("/records/calc", self.body),
            ("/records/restore", {"guild": GUILD, "restore": [{"tab": "t", "cell": "A1"}], "actor": "operator-1"}),
            ("/policy/apply", {"guild": GUILD, "ratios": [{"key": "w1", "pct": 70}], "actor": "operator-1"}),
            ("/policy/lift", {"guild": GUILD, "keys": ["w1"], "actor": "operator-1", "approved_by": "operator-1"}),
            ("/recalc", {"guild": GUILD, "tab": "t", "cell": "A1", "value": "1", "actor": "operator-1"}),
        ]
        for path, body in writes:
            got = self.client.post(path, headers=H, json=body)
            self.assertEqual((path, got.status_code, got.json().get("detail")), (path, 409, "job_running"))
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v1")
        self.assertEqual(self.client.get(f"/policy/{GUILD}", headers=H).status_code, 200)
        # another guild's writes are not held by this guild's job
        other = dict(self.body, guild="synth-other")
        self.assertEqual(self.client.post("/records/calc", headers=H, json=other).json()["unresolved"], ["no_calc_store"])

    def test_a_job_claimed_during_the_write_undoes_it_and_answers_409(self):
        """The job's reload ran before this write was committed: answered 200, the write would be lost at its commit."""
        holder = {}

        def claim_meanwhile():
            holder["job"] = self.job_claims_and_writes_its_sheet()

        with mock.patch.object(app_mod.record_layout, "apply", fake_record_write(self.settings.work_dir, claim_meanwhile)):
            got = self.client.post("/records/calc", headers=H, json=self.body)
        self.assertEqual((got.status_code, got.json()["detail"]), (409, "job_started"))
        web = self.volume.view("web") / GUILD
        self.assertEqual((web / "calc.sqlite").read_bytes(), b"calc-v1")  # the container's view is back as committed
        self.assertFalse((web / "calc.sqlite-journal").exists())  # a side file the write made is gone too
        self.assertNotIn("web", self.volume.commits)
        self.job_finishes(holder["job"])
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v2-from-the-new-sheet")

    def test_a_job_that_finished_during_the_write_also_undoes_it(self):
        """The reverse: the job committed its new store while this write ran on the old one. Committing the write would
        put the old store (plus the record) over the job's."""
        job = self.store.put(guild=GUILD, game="zeus", workbook_ref="synthetic.xlsx", actor="operator-1")

        def run_whole_job_meanwhile():
            self.store.claim(runner="modal")
            self.volume.reload("job")
            (self.volume.view("job") / GUILD / "calc.sqlite").write_bytes(b"calc-v2-from-the-new-sheet")
            self.job_finishes(job)

        with mock.patch.object(app_mod.record_layout, "apply", fake_record_write(self.settings.work_dir, run_whole_job_meanwhile)):
            got = self.client.post("/records/calc", headers=H, json=self.body)
        self.assertEqual((got.status_code, got.json()["detail"]), (409, "job_started"))
        self.assertEqual(self.volume.committed_bytes(f"{GUILD}/calc.sqlite"), b"calc-v2-from-the-new-sheet")

    def test_a_store_that_cannot_answer_refuses_the_write_with_503_and_writes_nothing(self):
        with mock.patch.object(self.store, "guild_job_mark", side_effect=RuntimeError("db down")), \
                mock.patch.object(app_mod.record_layout, "apply", fake_record_write(self.settings.work_dir)) as apply:
            got = self.client.post("/records/calc", headers=H, json=self.body)
        self.assertEqual((got.status_code, got.json()["detail"]), (503, "store_unavailable"))
        self.assertEqual((self.volume.view("web") / GUILD / "calc.sqlite").read_bytes(), b"calc-v1")
        del apply

    def test_a_policy_read_answers_at_once_while_a_job_runs_in_the_job_function(self):
        """2026-12-02 preview (before #104): 분배 비율 said "작업 서버에 연결하지 못해" while another job ran, because the
        graph ran inside the web container. Now the wake hands the job to the job function (here a thread) and the web
        container answers reads at once; only the guild's writes wait."""
        release = threading.Event()
        started = threading.Event()

        def slow_pipeline(*_args, **_kwargs):
            started.set()
            release.wait(30)
            return {"status": "failed", "fail_code": "synthetic", "issues": []}

        job_settings = Settings(token=TOKEN, work_dir=self.volume.view("job"), model_cache_dir=self.tmp / "c",
                                review_store=self.tmp / "r", model="none", runner="modal", upload_roots=[self.tmp])
        (self.tmp / "book.xlsx").write_bytes(b"PK synthetic")
        threads = []

        def dispatch():  # the Modal spawn of run_job: another container, here another thread
            thread = threading.Thread(target=process_next, args=(self.store, job_settings),
                                      kwargs={"after_claim": lambda: self.volume.reload("job")}, daemon=True)
            thread.start()
            threads.append(thread)

        app = create_app(self.settings, self.store, on_change=lambda: self.volume.commit("web"), dispatch=dispatch,
                         refresh=lambda: self.volume.reload("web"), refresh_prefixes=modal_app.GUILD_FILE_ROUTES)
        client = TestClient(app)
        self.store.put(guild=GUILD, game="zeus", workbook_ref=str(self.tmp / "book.xlsx"), actor="operator-1")
        with mock.patch.object(worker_mod, "run_pipeline", slow_pipeline), mock.patch.object(worker_mod, "resolve_workbook", lambda ref, roots: Path(ref)):
            woke = client.post("/jobs/wake", headers=H)
            self.assertTrue(woke.json()["dispatched"])
            self.assertTrue(started.wait(10))
            began = time.monotonic()
            read = client.get(f"/policy/{GUILD}", headers=H)
            took = time.monotonic() - began
            refused = client.post("/policy/apply", headers=H, json={"guild": GUILD, "ratios": [{"key": "w1", "pct": 70}], "actor": "operator-1"})
            release.set()
            for thread in threads:
                thread.join(30)
        self.assertEqual(read.status_code, 200)
        self.assertLess(took, 2.0)
        self.assertEqual((refused.status_code, refused.json()["detail"]), (409, "job_running"))
        with mock.patch.object(app_mod.policy_mod, "apply_adjustment", return_value={"changed": [], "recomputed": 0, "verify_pass": True}):
            after = client.post("/policy/apply", headers=H, json={"guild": GUILD, "ratios": [{"key": "w1", "pct": 70}], "actor": "operator-1"})
        self.assertEqual(after.status_code, 200, after.text)


class JobReloadOrderTest(unittest.TestCase):
    def test_the_job_function_reloads_the_volume_after_its_claim_not_before(self):
        """A reload before the claim left a window: a write committed between the reload and the claim was neither in
        the run nor refused (no job was running yet), and the job's commit overwrote it."""
        tmp = Path(tempfile.mkdtemp(prefix="ax-reload-order-"))
        try:
            events = []
            store = SqliteJobStore(tmp / "jobs.sqlite")
            real_claim = store.claim

            def claim(runner=None):
                events.append("claim")
                return real_claim(runner=runner)

            store.claim = claim
            settings = Settings(token=TOKEN, work_dir=tmp / "work", model_cache_dir=tmp / "c", review_store=tmp / "r", model="none")
            self.assertIsNone(process_next(store, settings, after_claim=lambda: events.append("reload")))
            self.assertEqual(events, ["claim"])  # nothing claimed: no reload
            store.put(guild=GUILD, game="zeus", workbook_ref=str(tmp / "missing.xlsx"), actor="a")
            process_next(store, settings, after_claim=lambda: events.append("reload"))
            self.assertEqual(events, ["claim", "claim", "reload"])
            env = {"GUILDOPS_JOB_TOKEN": TOKEN, "GUILDOPS_PIPELINE_MODEL": "none", "GUILDOPS_PIPELINE_WORK_DIR": str(tmp / "work"),
                   "GUILDOPS_PIPELINE_MODEL_CACHE": str(tmp / "c"), "GUILDOPS_PIPELINE_REVIEW_STORE": str(tmp / "r"),
                   "GUILDOPS_UPLOAD_ROOT": str(tmp)}
            with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(worker_mod, "process_next") as run:
                os.environ.pop("GUILDOPS_JOB_DB_DSN", None)
                run.return_value = None
                reload = mock.Mock()
                modal_app.run_one(commit=None, refresh=reload, env={**env, "GUILDOPS_JOB_DB_DSN": "unused"})
            reload.assert_not_called()  # run_one leaves the reload to the claim
            self.assertIs(run.call_args.kwargs["after_claim"], reload)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
