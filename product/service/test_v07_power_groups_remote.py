"""054 power from side-by-side groups run for real (2026-12-01, Hit2 `공명방`). Synthetic seed only; each scenario rolls back.

ax-agent reads four parties side by side (`닉네임 | 스펙(공명방)` in C/D, F/G, J/K, M/N) as one member table and sends one
payload whose rows sit in several power columns (`columns`). Bad cases that must fail: a grouped payload refused as a
whole (046/048 checked every cell against the one `column`), a row in a column outside `columns`, a `columns` list whose
first is not `column` or that repeats a letter, and a payload without `columns` that now lets a second column through.
Needs product/db/v07 001-051 and 054 on a throwaway localhost Postgres (GUILDOPS_V07_LOCAL_DSN) or the linked
ax-guildops.
"""

from __future__ import annotations

import json
import os
import unittest

from product.service.test_v07_sheet_power_remote import (
    ALPHA,
    BRAVO,
    CHARLIE,
    JOB,
    OPERATOR,
    _clean,
    _expect,
    _j,
    _job,
    _keep,
    _scenario,
    _snapshots,
    _worker,
)

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"


def _payload(rows: list[tuple[str, str, int | None]], column: str = "D", columns: list[str] | None = ["D", "G"]) -> str:
    doc = {"tab": "합성 공명방", "column": column, "header": "스펙(공명방)",
           "rows": [{"name": n, "cell": c, "value": v, "reason": None if v is not None else "blank"} for n, c, v in rows]}
    if columns is not None:
        doc["columns"] = columns
    return json.dumps(doc, ensure_ascii=False).replace("'", "''")


def _store(payload: str) -> str:
    return _worker() + _keep("h1_store", f"select guildops_v07.ingest_job_store_power('{JOB}', '{payload}'::jsonb) as stored")


def _refused(token: str, payload: str) -> str:
    return _worker() + _expect(token, f"perform guildops_v07.ingest_job_store_power('{JOB}', '{payload}'::jsonb)")


PARTIES = [("synthetic-zeus-alpha", "D6", 1000), ("synthetic-zeus-bravo", "G6", 3000), ("synthetic-zeus-charlie", "G7", None)]


@unittest.skipUnless(LIVE, "GUILDOPS_V07_LIVE=1")
class V07PowerGroupsRemoteTest(unittest.TestCase):
    def test_rows_of_every_party_column_are_stored_with_their_own_cells(self):
        rows = _scenario(_clean() + _job() + _store(_payload(PARTIES)) + _snapshots())
        last = rows[-1]
        self.assertEqual(_j(last["stored"]), {"stored": 2, "gaps": 1, "unknown": 0})
        self.assertEqual([s[:5] for s in _j(last["snaps"])], [
            [ALPHA, 1000, "sheet", "합성 공명방", "D6"],
            [BRAVO, 3000, "sheet", "합성 공명방", "G6"],
        ])
        self.assertEqual(_j(last["gaps"]), [[CHARLIE, None, "G7", "blank"]])  # an empty 스펙 cell is a gap, never 0

    def test_a_row_outside_the_listed_columns_is_refused(self):
        rows = _scenario(_clean() + _job() + _refused("bad_row", _payload(PARTIES + [("synthetic-zeus-echo", "K6", 5)]))
                         + "select 1 as ok;")
        self.assertEqual(rows[-1]["ok"], 1)

    def test_columns_must_start_with_the_column_and_not_repeat(self):
        rows = _scenario(
            _clean() + _job()
            + _refused("bad_power", _payload(PARTIES, column="D", columns=["G", "D"]))
            + _refused("bad_power", _payload(PARTIES, column="D", columns=["D", "G", "G"]))
            + _refused("bad_power", _payload(PARTIES, column="D", columns=["D", "g1"]))
            + "select 1 as ok;"
        )
        self.assertEqual(rows[-1]["ok"], 1)

    def test_without_columns_a_second_column_is_still_refused(self):
        rows = _scenario(_clean() + _job() + _refused("bad_row", _payload(PARTIES, columns=None)) + "select 1 as ok;")
        self.assertEqual(rows[-1]["ok"], 1)


if __name__ == "__main__":
    unittest.main()
