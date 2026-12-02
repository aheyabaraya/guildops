"""027 ingest tables match stream A's contract: issue kinds, job statuses, guild_apply values.

Reads A's sources (ax-agent/pipeline/issues.py CATALOG, ax-agent/jobserver/store.py STATUSES) and
the SQL text. Fails when a kind is added on one side only. Synthetic: no workbook is read.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "product" / "db" / "v07" / "027_ingest_jobs.sql"
# A's 030 widens the issue kinds (stream A, feat/v3-a-lift). It is read when present.
SQL_030 = ROOT / "product" / "db" / "v07" / "030_ingest_files_and_worker.sql"
# 039 widens the list again (suspicious_label, operator chat, plan 22), 049 again (power_unresolved, D94). The list in
# force is the one in the last file of the apply order (product/service/v07_apply.py APPLY_FILES) that sets the check.
SQL_039 = ROOT / "product" / "db" / "v07" / "039_operator_chat.sql"
KIND_CHECK = re.compile(r"ingest_issues_kind_check check \(kind in \((.*?)\)\)", re.S)
PENDING_030 = {"policy_unresolved", "policy_text_conflict", "sibling_slot_mismatch"}
sys.path.insert(0, str(ROOT / "ax-agent"))

from jobserver.store import STATUSES  # noqa: E402
from pipeline.issues import CATALOG  # noqa: E402
from product.service.v07_apply import APPLY_FILES  # noqa: E402


def _kind_lists() -> list[tuple[str, set[str]]]:
    """(file name, kinds) for each file in the apply order that sets ingest_issues_kind_check, oldest first."""
    out = []
    for path in APPLY_FILES:
        match = KIND_CHECK.search(Path(path).read_text(encoding="utf-8"))
        if match:
            out.append((Path(path).name, set(re.findall(r"'([a-z_]+)'", match.group(1)))))
    return out


def _in_list(sql: str, column: str) -> set[str]:
    match = re.search(rf"{column} text not null check \(\s*{column} in \(([^)]*)\)\)", sql, re.S)
    if match is None:
        match = re.search(rf"check \(\s*{column} in \(([^)]*)\)", sql, re.S)
    assert match is not None, f"no check list for {column}"
    return set(re.findall(r"'([a-z_]+)'", match.group(1)))


class IngestContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sql = SQL.read_text(encoding="utf-8")

    def test_issue_kinds_are_the_catalog_kinds(self):
        kinds = set(re.findall(r"'([a-z_]+)'", re.search(r"kind in \((.*?)\)\),", self.sql, re.S).group(1)))
        if SQL_030.exists():
            widened = SQL_030.read_text(encoding="utf-8")
            match = re.search(r"kind in \((.*?)\)\)", widened, re.S)
            self.assertIsNotNone(match, "030 has no issue kind list")
            kinds |= set(re.findall(r"'([a-z_]+)'", match.group(1)))
            latest = set(kinds)
            if SQL_039.exists():
                self.assertIsNotNone(KIND_CHECK.search(SQL_039.read_text(encoding="utf-8")), "039 has no issue kind list")
            newest = "027/030"
            for name, listed in _kind_lists():
                self.assertTrue(latest <= listed, f"{name} dropped a kind an earlier file allowed")
                latest, newest = listed, name
            self.assertEqual(latest, set(CATALOG), f"the newest SQL kind list ({newest}) drifted from ax-agent/pipeline/issues.py CATALOG")
        else:
            # Until 030 is on main, the catalog may name kinds that only 030 adds (stream A, lift branch).
            self.assertTrue(kinds <= set(CATALOG), "027 names a kind the catalog does not have")
            self.assertTrue(set(CATALOG) - kinds <= PENDING_030, "a catalog kind is missing from 027 and is not a known 030 kind")
        self.assertIn("classification_failed", kinds)
        self.assertIn("model_failed", kinds)

    def test_job_statuses_include_needs_review_and_match_the_store(self):
        self.assertEqual(_in_list(self.sql, "status"), set(STATUSES))
        self.assertIn("needs_review", STATUSES)

    def test_guild_apply_values_match_the_catalog(self):
        applies = _in_list(self.sql, "guild_apply")
        self.assertEqual(applies, {spec["guild_apply"] for spec in CATALOG.values()})

    def test_members_are_not_granted_ingest_rows(self):
        self.assertNotIn("member", self.sql.split("ingest_jobs enable row level security", 1)[1].split("drop policy", 1)[0])
        self.assertIn("m.role in ('operator', 'approver')", self.sql)


if __name__ == "__main__":
    unittest.main()
