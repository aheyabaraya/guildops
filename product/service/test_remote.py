"""Remote store stays off by default. Wrong projects are refused. Writes flush."""

from __future__ import annotations

import unittest
from pathlib import Path

from product.service.store import (
    ALLOWED_REMOTE_REF,
    DualConn,
    active_backend,
    bind_sql,
    connect,
    is_write_sql,
    remote_dsn,
    remote_project,
    run_linked_sql,
    source_of_truth,
)

ROOT = Path(__file__).resolve().parents[2]
SCENARIO = ROOT / "examples" / "db" / "draft" / "scenario_month.sql"


class RemoteStoreTest(unittest.TestCase):
    def test_default_backend_is_sqlite(self):
        self.assertEqual(active_backend({}), "sqlite")
        self.assertEqual(source_of_truth({}), "sqlite")
        self.assertEqual(active_backend({"GUILDOPS_STORE": "remote"}), "remote")

    def test_forbidden_project_is_refused(self):
        with self.assertRaises(ValueError):
            remote_project("aheyabaraya_prod")
        with self.assertRaises(ValueError):
            remote_dsn({"GUILDOPS_DATABASE_URL": "postgresql://postgres.mwcauaqvuqoyamoeahso@host/postgres"})

    def test_allowed_ref_is_accepted(self):
        url = f"postgresql://postgres.{ALLOWED_REMOTE_REF}@example.supabase.com/postgres"
        self.assertEqual(remote_dsn({"GUILDOPS_DATABASE_URL": url}), url)

    def test_writes_flush_on_commit_and_selects_do_not(self):
        pushed = []
        conn = DualConn(connect(), pushed.extend)
        conn.execute("SELECT game_key FROM games")
        self.assertEqual(pushed, [])
        with conn:
            conn.execute("INSERT INTO games (game_key) VALUES (?)", ("synthetic-remote-game",))
        self.assertEqual(len(pushed), 1)
        self.assertIn("synthetic-remote-game", pushed[0])
        self.assertTrue(is_write_sql(pushed[0]))
        conn.close()

    def test_bind_sql_quotes_text(self):
        sql = bind_sql("INSERT INTO users (user_id, display_name) VALUES (?, ?)", ("u-1", "O'Brien"))
        self.assertEqual(sql, "INSERT INTO users (user_id, display_name) VALUES ('u-1', 'O''Brien')")

    def test_rollback_does_not_flush(self):
        pushed = []
        conn = DualConn(connect(), pushed.extend)
        try:
            with conn:
                conn.execute("INSERT INTO games (game_key) VALUES (?)", ("rollback-game",))
                raise RuntimeError("boom")
        except RuntimeError:
            pass
        self.assertEqual(pushed, [])
        row = conn.execute("SELECT game_key FROM games WHERE game_key = ?", ("rollback-game",)).fetchone()
        self.assertIsNone(row)
        conn.close()

    def test_failed_flush_keeps_pending_for_retry(self):
        calls = []

        def pusher(statements):
            calls.append(list(statements))
            if len(calls) == 1:
                raise ValueError("remote_sql_failed")

        conn = DualConn(connect(), pusher)
        with self.assertRaises(ValueError):
            with conn:
                conn.execute("INSERT INTO games (game_key) VALUES (?)", ("retry-game",))
        self.assertEqual(len(calls), 1)
        conn.commit()
        self.assertEqual(len(calls), 2)
        self.assertIn("retry-game", calls[1][0])
        conn.close()

    def test_executescript_is_refused(self):
        conn = DualConn(connect(), lambda _statements: None)
        with self.assertRaises(ValueError):
            conn.executescript("INSERT INTO games (game_key) VALUES ('nope');")
        conn.close()

    def test_dashboard_selects_do_not_flush(self):
        from product.service.pipeline import dashboard_view

        local = connect()
        local.executescript(SCENARIO.read_text(encoding="utf-8"))
        pushed = []
        conn = DualConn(local, pushed.extend)
        view = dashboard_view(conn, "u-zeus-mem", "g-zeus")
        self.assertTrue(view["allowed"])
        self.assertEqual(pushed, [])
        conn.close()

    def test_tonight_split_flushes_writes(self):
        from product.service.pipeline import create_tonight_split

        local = connect()
        local.executescript(SCENARIO.read_text(encoding="utf-8"))
        pushed = []
        conn = DualConn(local, pushed.extend)
        created = create_tonight_split(
            conn,
            guild_id="g-zeus",
            actor_id="u-zeus-op",
            participant_ids=["c-zeus-a", "c-zeus-b"],
            boss_name="remote-tonight",
            sale_minor=100,
            occurred_on="2026-11-23",
        )
        joined = "\n".join(pushed)
        self.assertTrue(created["run_id"])
        self.assertIn("INSERT INTO events", joined)
        self.assertIn("INSERT INTO settlement_runs", joined)
        self.assertIn("UPDATE events", joined)
        conn.close()


class RemoteDashboardLiveTest(unittest.TestCase):
    def test_member_dashboard_reads_ax_guildops(self):
        try:
            from product.service.pipeline import dashboard_view
            from product.service.store import connect_remote
        except Exception:
            self.skipTest("remote extras missing")
        try:
            conn = connect_remote()
        except (ValueError, FileNotFoundError, OSError) as exc:
            self.skipTest(str(exc))
        try:
            view = dashboard_view(conn, "u-zeus-mem", "g-zeus")
            self.assertTrue(view["allowed"])
            self.assertEqual(view["guild_id"], "g-zeus")
            self.assertIn("recap", view)
            self.assertIn("combat", view)
        finally:
            conn.close()

    def test_write_reaches_ax_guildops(self):
        from product.service.store import DualConn, connect_remote

        try:
            conn = connect_remote()
        except (ValueError, FileNotFoundError, OSError) as exc:
            self.skipTest(str(exc))
        marker = "remote-link-write"
        try:
            with conn:
                conn.execute(
                    "INSERT INTO audit_events (audit_id, guild_id, actor_id, action, target_id, detail) VALUES (?, ?, ?, ?, ?, ?)",
                    ("audit-remote-link", "g-zeus", "u-zeus-op", marker, "test", "synthetic"),
                )
            payload = run_linked_sql(
                "SELECT count(*)::int AS n FROM audit_events WHERE action = 'remote-link-write';"
            )
            self.assertEqual(payload["rows"][0]["n"], 1)
        finally:
            try:
                run_linked_sql("DELETE FROM audit_events WHERE action = 'remote-link-write';")
            except ValueError:
                pass
            conn.close()


if __name__ == "__main__":
    unittest.main()
