"""Job server log: one JSON line per event (claimed, node start/end with seconds and model calls, finished, wake).

Run: product/bin/ax-pipeline test. Synthetic workbook only.
Bad cases that must fail: a line that carries a DSN, a token, a key, a path, a tab name or an amount; a job that runs
without writing claimed / node / finished lines (the 2026-11-30 walkthrough found job.log at 0 bytes).
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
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

from jobserver import joblog  # noqa: E402
from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings, Worker, process_next, step_logger  # noqa: E402
from pipeline import nodes as pipeline_nodes  # noqa: E402
from pipeline.graph import graph_order  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402

TOKEN = "synthetic-log-token-abc123"
DSN = "postgres://guildops_worker_login:synthetic-pass@aws-0-region.pooler.example:6543/postgres"
TAB = "Synth분배로그"


class LogCapture(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        joblog.set_stream(self.stream)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        joblog.set_stream(None)
        self.tmp.cleanup()

    def lines(self) -> list[dict]:
        return [json.loads(text) for text in self.stream.getvalue().splitlines() if text.strip()]


class JobLogLineTest(LogCapture):
    def test_a_dsn_a_token_or_a_key_never_reaches_the_log(self):
        joblog.log("job_finished", job=DSN, status=TOKEN, fail_code="sk-ant-api03-synthetic", failed_node="user:pw@host")
        joblog.log("job_finished", job="11111111-2222-4333-8444-555555555555", fail_code="password=synthetic")
        text = self.stream.getvalue()
        for secret in (DSN, "postgres", TOKEN, "sk-ant", "synthetic-pass", "pw@host", "password"):
            self.assertNotIn(secret, text)
        first, second = self.lines()
        self.assertEqual(first["dropped"], ["fail_code", "failed_node", "job", "status"])
        self.assertEqual(second["job"], "11111111-2222-4333-8444-555555555555")

    def test_names_paths_amounts_and_unknown_keys_are_dropped(self):
        joblog.log("node_end", node=TAB, job="j1", seconds=1.234, model_calls=2, tab="x", amount=125000, workbook="/tmp/book.xlsx")
        joblog.log("job_claimed", job="/var/uploads/book.xlsx", game="zeus")
        text = self.stream.getvalue()
        for leak in (TAB, "125000", "book.xlsx", "/tmp", "/var"):
            self.assertNotIn(leak, text)
        first, second = self.lines()
        self.assertEqual((first["seconds"], first["model_calls"]), (1.234, 2))
        self.assertEqual(sorted(first["dropped"]), ["amount", "node", "tab", "workbook"])
        self.assertEqual((second["game"], second["dropped"]), ("zeus", ["job"]))

    def test_the_start_line_names_the_store_kind_and_model_only(self):
        joblog.log("server_start", model="local", store="db")
        (row,) = self.lines()
        self.assertEqual((row["model"], row["store"], "dropped" in row), ("local", "db", False))

    def test_an_unknown_event_writes_nothing_and_a_broken_stream_never_raises(self):
        joblog.log("free_text", job="j1")
        self.assertEqual(self.stream.getvalue(), "")

        class Broken:
            def write(self, _text):
                raise OSError("closed")

            def flush(self):
                pass

        joblog.set_stream(Broken())
        joblog.log("wake", requeued=1)  # no exception


class WorkerLogTest(LogCapture):
    def setUp(self):
        super().setUp()
        self.uploads = self.dir / "uploads"
        self.uploads.mkdir()
        self.settings = Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=self.dir / "work",
                                 model_cache_dir=self.dir / "cache", review_store=self.dir / "reviews", model="none")
        self.store = SqliteJobStore(self.dir / "work" / "jobs.sqlite")

    def test_a_job_writes_claimed_each_node_start_and_end_and_finished(self):
        simple_book(self.uploads / "book.xlsx", tab=TAB)
        job_id = self.store.put(guild="synth-guild", game="zeus", workbook_ref="book.xlsx", actor="operator-1")
        result = process_next(self.store, self.settings)
        rows = self.lines()
        events = [row["event"] for row in rows]
        self.assertEqual(events[0], "job_claimed")
        self.assertEqual(events[-1], "job_finished")
        order = graph_order()
        self.assertEqual([row["node"] for row in rows if row["event"] == "node_start"], order)
        ends = [row for row in rows if row["event"] == "node_end"]
        self.assertEqual([row["node"] for row in ends], order)
        self.assertTrue(all(isinstance(row["seconds"], float) and isinstance(row["model_calls"], int) for row in ends))
        finished = rows[-1]
        self.assertEqual((finished["job"], finished["status"]), (job_id, result["status"]))
        self.assertEqual(finished["model_calls"], int((result.get("cost") or {}).get("calls") or 0))
        self.assertEqual(sum(row["model_calls"] for row in ends), finished["model_calls"])
        self.assertTrue(all(row["job"] == job_id for row in rows))
        text = self.stream.getvalue()
        for leak in (TAB, str(self.dir), "book.xlsx", TOKEN):
            self.assertNotIn(leak, text)
        self.assertFalse(any("dropped" in row for row in rows))  # the worker only sends codes and counts

    def test_a_failed_job_logs_the_failure_code_and_no_start_after_the_stop(self):
        (self.uploads / "bad.xlsx").write_bytes(b"not a zip")
        self.store.put(guild="synth-guild", game="zeus", workbook_ref="bad.xlsx", actor="operator-1")
        process_next(self.store, self.settings)
        rows = self.lines()
        finished = rows[-1]
        self.assertEqual((finished["event"], finished["status"], finished["failed_node"]), ("job_finished", "failed", "frame"))
        self.assertEqual([row["node"] for row in rows if row["event"] == "node_start"], ["frame"])

    def assert_full_run(self, rows: list[dict], job_id: str) -> None:
        mine = [row for row in rows if row.get("job") == job_id]
        events = [row["event"] for row in mine]
        self.assertEqual(events[0], "job_claimed", events)
        self.assertEqual(events[-1], "job_finished", events)
        order = graph_order()
        self.assertEqual([row["node"] for row in mine if row["event"] == "node_start"], order)
        ends = [row for row in mine if row["event"] == "node_end"]
        self.assertEqual([row["node"] for row in ends], order)
        self.assertTrue(all(isinstance(row["seconds"], float) and isinstance(row["model_calls"], int) for row in ends))
        self.assertEqual(sum(row["model_calls"] for row in ends), mine[-1]["model_calls"])

    def test_a_job_drained_by_the_wake_endpoint_writes_every_line(self):
        simple_book(self.uploads / "book.xlsx", tab=TAB)
        job_id = self.store.put(guild="synth-guild", game="zeus", workbook_ref="book.xlsx", actor="operator-1")
        client = TestClient(create_app(self.settings, self.store))
        answer = client.post("/jobs/wake", headers={"X-Job-Token": TOKEN})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual([item["status"] for item in answer.json()["ran"]], ["confirmed"])
        rows = self.lines()
        self.assertEqual(rows[0]["event"], "wake")
        self.assert_full_run(rows, job_id)
        done = rows[-1]
        self.assertEqual((done["event"], done["ran"], done["runner"]), ("wake_done", 1, "local"))
        self.assertNotIn(TAB, self.stream.getvalue())

    def test_a_job_polled_by_the_worker_thread_writes_every_line(self):
        simple_book(self.uploads / "book.xlsx", tab=TAB)
        job_id = self.store.put(guild="synth-guild", game="zeus", workbook_ref="book.xlsx", actor="operator-1")
        self.settings.poll_seconds = 0.05
        worker = Worker(self.store, self.settings)
        worker.start()
        try:
            for _ in range(200):
                if any(row["event"] == "job_finished" for row in self.lines()):
                    break
                time.sleep(0.05)
        finally:
            worker.stop()
            worker.join(timeout=10)
        self.assert_full_run(self.lines(), job_id)

    def test_a_store_that_fails_in_the_worker_thread_is_logged_not_silent(self):
        class Broken:
            def claim(self, runner=None):
                raise RuntimeError("synthetic")

        self.settings.poll_seconds = 0.05
        worker = Worker(Broken(), self.settings)
        worker.start()
        try:
            for _ in range(100):
                if self.lines():
                    break
                time.sleep(0.05)
        finally:
            worker.stop()
            worker.join(timeout=10)
        row = self.lines()[0]
        self.assertEqual((row["event"], row["where"], row["code"]), ("worker_error", "poll", "RuntimeError"))

    def test_wake_logs_counts_and_never_the_token(self):
        client = TestClient(create_app(self.settings, self.store))
        self.assertEqual(client.post("/jobs/wake", headers={"X-Job-Token": TOKEN}).status_code, 200)
        rows = self.lines()
        self.assertEqual(rows[0]["event"], "wake")
        self.assertEqual((rows[0]["requeued"], rows[0]["expired"]), (0, 0))
        self.assertNotIn(TOKEN, self.stream.getvalue())


def _at(row: dict) -> float:
    return datetime.strptime(row["ts"], "%Y-%m-%dT%H:%M:%S.%fZ").timestamp()


class NodeTimingTest(LogCapture):
    """H3 (job e8f87271, 2026-11-30): every node_end said 0.0 s while the lines were ~1.5 s apart, because the step write
    (psql to the pooler) ran between one node's start line and the next node's end line and was counted nowhere.
    Bad cases: a node that sleeps reporting 0, the step write counted inside the next node, no store time at all."""

    NODE_SLEEP = 0.3
    STEP_SLEEP = 0.25

    def setUp(self):
        super().setUp()
        self.uploads = self.dir / "uploads"
        self.uploads.mkdir()
        self.settings = Settings(token=TOKEN, upload_roots=[self.uploads], work_dir=self.dir / "work",
                                 model_cache_dir=self.dir / "cache", review_store=self.dir / "reviews", model="none")
        step_sleep = self.STEP_SLEEP

        class SlowStepStore(SqliteJobStore):
            def step(self, job_id, node):  # stands in for the psql round trip to the pooler
                time.sleep(step_sleep)
                return super().step(job_id, node)

        self.store = SlowStepStore(self.dir / "work" / "jobs.sqlite")

    def test_a_node_with_a_known_sleep_reports_its_duration_and_the_step_write_apart(self):
        simple_book(self.uploads / "book.xlsx", tab=TAB)
        job_id = self.store.put(guild="synth-guild", game="zeus", workbook_ref="book.xlsx", actor="operator-1")
        original = pipeline_nodes.NODE_FUNCS["evidence"]
        nap = self.NODE_SLEEP

        seen = {}
        store = self.store

        def slow_evidence(state):
            seen["step"] = store.get(job_id)["step"]  # what the panel shows while this node runs
            time.sleep(nap)
            return original(state)

        with mock.patch.dict(pipeline_nodes.NODE_FUNCS, {"evidence": slow_evidence}):
            process_next(self.store, self.settings)
        rows = [row for row in self.lines() if row.get("job") == job_id]
        ends = {row["node"]: row for row in rows if row["event"] == "node_end"}
        starts = {row["node"]: row for row in rows if row["event"] == "node_start"}
        self.assertEqual(list(ends), graph_order())
        slow = ends["evidence"]
        self.assertGreaterEqual(slow["seconds"], self.NODE_SLEEP, slow)
        for node, row in ends.items():
            self.assertGreaterEqual(row["store_seconds"], self.STEP_SLEEP - 0.01, (node, row))
            # the line gap is the node's own time only: its step write came before its start line
            gap = _at(row) - _at(starts[node])
            self.assertAlmostEqual(gap, row["seconds"], delta=0.15, msg=(node, gap, row))
        # 2026-12-01: the step names the node that is running (before: the node that had just ended)
        self.assertEqual(seen["step"], "evidence")
        self.assertFalse(any("dropped" in row for row in rows))

    def test_a_skipped_node_says_so_instead_of_a_bare_zero(self):
        class Store:
            def step(self, job_id, node):
                pass

        on_step, first, start = step_logger(Store(), "job-1")
        start(first)
        on_step(first, {"node_log": [{"node": first, "ok": True, "seconds": 0.0, "skipped": True, "model_calls": 0}]})
        end = [row for row in self.lines() if row["event"] == "node_end"][0]
        self.assertTrue(end["skipped"])
        self.assertIn("store_seconds", end)


if __name__ == "__main__":
    unittest.main()
