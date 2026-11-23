"""Remote store stays off by default. Wrong projects are refused."""

from __future__ import annotations

import unittest

from service.store import (
    ALLOWED_REMOTE_REF,
    active_backend,
    remote_dsn,
    remote_project,
    source_of_truth,
)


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


class RemoteDashboardLiveTest(unittest.TestCase):
    def test_member_dashboard_reads_ax_guildops(self):
        try:
            from service.pipeline import dashboard_view
            from service.store import connect_remote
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


if __name__ == "__main__":
    unittest.main()
