"""The face's Postgres store, run for real (node) against a database with product/db/v07 applied.

Live only (GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN). A proposal of a distribution version must
reach the SQL as an array: a JSON string instead made every proposal fail with ratios_missing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from pathlib import Path

LIVE = os.environ.get("GUILDOPS_V07_LIVE") == "1"
ROOT = Path(__file__).resolve().parents[2]
FACE = ROOT / "product" / "face"


@unittest.skipUnless(LIVE and shutil.which("node"), "GUILDOPS_V07_LIVE=1 and node")
class V07EngineRemoteTest(unittest.TestCase):
    def test_a_ratio_proposal_reaches_sql_as_an_array(self):
        script = (
            'import { getSql } from "./lib/data/postgres.js";\n'
            "const sql = getSql();\n"
            'const OP = "cccccccc-0001-4000-8000-000000000001";\n'
            'const list = [{ key: "w1", pct: 70 }, { key: "w2", pct: 30 }];\n'
            "try {\n"
            "  await sql.begin(async (tx) => {\n"
            "    await tx`insert into guildops_v07.distribution_policy_versions (guild_id, version, method, origin, params, ratios, status, note, created_by, approved_by, approved_at) values ('bbbbbbbb-0001-4000-8000-000000000001', 1, 'sheet_formula', 'sheet', '{\"w_power\": 0.5, \"w_participation\": 0.5}'::jsonb, ${tx.json([{ key: 'w1', role: 'power', value: 0.5, pct: 50, adjustable: true, group: 'weights' }, { key: 'w2', role: 'participation', value: 0.5, pct: 50, adjustable: true, group: 'weights' }])}, 'approved', 'base', 'cccccccc-0001-4000-8000-000000000001', 'cccccccc-0001-4000-8000-000000000002', now())`;\n"
            "    await tx`set local role guildops_app`;\n"
            "    await tx`select set_config('app.user_id', ${OP}, true)`;\n"
            "    const r = await tx`select guildops_v07.propose_distribution_version('g-zeus', ${OP}::uuid, 'live', ${tx.json(list)}::jsonb) as id`;\n"
            "    console.log('ok ' + r[0].id);\n"
            "    throw new Error('rollback');\n"
            "  });\n"
            "} catch (err) {\n"
            "  console.log(err.message === 'rollback' ? 'rolled-back' : 'ERR ' + err.message);\n"
            "}\n"
            "process.exit(0);\n"
        )
        env = dict(os.environ, GUILDOPS_DATABASE_URL=os.environ["GUILDOPS_V07_LOCAL_DSN"])
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=FACE, env=env, capture_output=True, text=True, timeout=120)
        self.assertIn("ok ", out.stdout, out.stdout + out.stderr)
        self.assertNotIn("ERR", out.stdout)


if __name__ == "__main__":
    unittest.main()
