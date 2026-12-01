"""A workbook uploaded in pieces (052) is the same file to the job server: claim, `read_file`, run (real-sheet test 2026-12-01).

Runs against a throwaway LOCAL Postgres with 001-052 applied (see product/db/v07/README.md):
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54339/guildops product/bin/ax-pipeline test
Synthetic bytes only. Skipped when the variable or psql is missing.
Bad cases that must fail: an unfinished upload (no job to claim), a piece changed after begin (hash mismatch at finish).
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import shutil
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

DSN = os.environ.get("GUILDOPS_V07_LOCAL_DSN", "")
if not DSN or shutil.which("psql") is None:
    raise unittest.SkipTest("needs GUILDOPS_V07_LOCAL_DSN (local Postgres with 001-052) and psql")
try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver.pgstore import DbError, PostgresJobStore, PsqlRunner  # noqa: E402
from jobserver.worker import Settings, process_next  # noqa: E402
from pipeline.test_graph import simple_book  # noqa: E402

RUN = PsqlRunner(DSN, local_only=True)
MIB = 1024 * 1024


def q(sql: str, **params):
    return RUN.rows(f"select coalesce(json_agg(t), '[]') from ({sql}) t", **params)


class ChunkedUploadJobServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.slug = f"chunk-{uuid.uuid4().hex[:10]}"
        self.user = str(uuid.uuid4())
        game = q("select id from guildops_v07.games where slug = 'zeus'")[0]["id"]
        RUN.execute("insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (:'g'::uuid, :'s', false, :'s'); "
                    "insert into guildops_v07.users (id, display_name) values (:'u'::uuid, 'synthetic-operator'); "
                    "insert into guildops_v07.memberships (user_id, guild_id, role) values (:'u'::uuid, guildops_v07.guild_uuid(:'s'), 'operator');",
                    g=game, s=self.slug, u=self.user)
        self.guild_id = q("select id from guildops_v07.guilds where slug = :'s'", s=self.slug)[0]["id"]
        self.store = PostgresJobStore(RUN, "test-worker")
        self.settings = Settings(token="t", work_dir=self.dir / "work", model_cache_dir=self.dir / "c", review_store=self.dir / "r", model="none")

    def tearDown(self):
        RUN.execute("delete from guildops_v07.ingest_uploads where guild_id = :'g'::uuid; "
                    "delete from guildops_v07.ingest_issues where guild_id = :'g'::uuid; "
                    "delete from guildops_v07.ingest_jobs where guild_id = :'g'::uuid; "
                    "delete from guildops_v07.ingest_files where guild_id = :'g'::uuid;", g=self.guild_id)
        self.tmp.cleanup()

    # the face's calls (lib/data/ingest-postgres.js), as the session's user; base64 is inlined (its alphabet has no quote)
    def as_user(self, sql: str, **params):
        return q(f"select set_config('app.user_id', :'u', false) as _s, ({sql}) as r", u=self.user, **params)[0]["r"]

    def send(self, data: bytes, *, skip: int = -1, tamper: int = -1) -> str:
        begun = self.as_user("select guildops_v07.ingest_upload_begin(:'s', :'u'::uuid, :'n'::int, :'h')",
                             s=self.slug, n=str(len(data)), h=hashlib.sha256(data).hexdigest())
        upload, size = begun["upload_id"], begun["chunk_bytes"]
        for seq in range(begun["chunk_count"]):
            if seq == skip:
                continue
            piece = bytearray(data[seq * size:(seq + 1) * size])
            if seq == tamper:
                piece[0] ^= 0xFF
            b64 = base64.b64encode(bytes(piece)).decode()
            self.as_user(f"select guildops_v07.ingest_upload_chunk(:'up'::uuid, :'u'::uuid, :'seq'::int, '{b64}')", up=upload, seq=str(seq))
        return upload

    def finish(self, upload: str) -> dict:
        return self.as_user("select guildops_v07.ingest_upload_finish(:'up'::uuid, :'u'::uuid, 'local')", up=upload)

    def synthetic(self, size: int) -> bytes:
        path = self.dir / "big.xlsx"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as book:
            book.writestr("[Content_Types].xml", "<Types/>")
            for i in range(0, size, 2 * MIB):
                book.writestr(f"xl/media/synthetic{i}.bin", secrets.token_bytes(min(2 * MIB, size - i)))
        return path.read_bytes()

    def test_an_8_mb_upload_in_pieces_is_claimed_and_read_byte_for_byte(self):
        data = self.synthetic(8 * MIB)
        queued = self.finish(self.send(data))
        job = self.store.claim(runner="local")
        self.assertIsNotNone(job)
        self.assertEqual(str(job["id"]), queued["job_id"])
        self.assertEqual(self.store.read_file(str(job["id"])), data)

    def test_a_workbook_uploaded_in_pieces_runs_through_the_graph(self):
        data = simple_book(self.dir / "b.xlsx").read_bytes()  # one piece; the 8 MB case above covers several
        queued = self.finish(self.send(data))
        result = process_next(self.store, self.settings)
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(q("select status from guildops_v07.ingest_jobs where id = :'j'::uuid", j=queued["job_id"])[0]["status"], "confirmed")

    def test_an_unfinished_or_tampered_upload_queues_nothing_to_claim(self):
        data = self.synthetic(3 * MIB)
        missing = self.send(data, skip=1)
        with self.assertRaises(DbError) as caught:
            self.finish(missing)
        self.assertIn("upload_incomplete", caught.exception.message)
        tampered = self.send(data, tamper=0)
        with self.assertRaises(DbError) as caught:
            self.finish(tampered)
        self.assertIn("upload_hash_mismatch", caught.exception.message)
        self.assertIsNone(self.store.claim(runner="local"))
        self.assertEqual(q("select count(*) as n from guildops_v07.ingest_files where guild_id = :'g'::uuid", g=self.guild_id)[0]["n"], 0)


if __name__ == "__main__":
    unittest.main()
