"""POST /screenshot/read (2026-12-02; D53, D61, D64, D65, D70): the screenshot read's model call in the job server.

Bad cases that must fail: a call without the job token, a guild that is not this guild (bad slug, unknown, another
game, a user who is not its operator) reaching the model, a non-image or an image over the face's limits reaching the
model, a read without a usage row, a usage row carrying the image, prompt or a name, the image written to the work
folder, and the API call built without the image, the pack's prompt or the schema.

Synthetic only: images are drawn by examples/ax-agent/screenshots/make_synthetic.py; no real screenshot is read.
`PostgresTest` needs a throwaway LOCAL Postgres with 001-065 applied (superuser DSN, for counting) and, to check the
grants too, a login role guildops_worker (GUILDOPS_V07_WORKER_DSN; without it the calls run as the superuser):
  GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54381/guildops \
  GUILDOPS_V07_WORKER_DSN=postgres://guildops_worker@127.0.0.1:54381/guildops .venv/bin/python -m unittest ...
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(HERE.parent), str(ROOT), str(ROOT / "examples" / "ax-agent" / "screenshots")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from fastapi.testclient import TestClient  # noqa: E402

import make_synthetic  # noqa: E402
from jobserver import modal_app  # noqa: E402
from jobserver import screenshot as ss  # noqa: E402
from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings  # noqa: E402

TOKEN = "synthetic-test-token"
ROSTER = ["synthetic-alpha", "synthetic-bravo", "synthetic-charlie"]
USER = "bbbbbbbb-0001-4000-8000-000000000001"
REWARD = make_synthetic.render(make_synthetic.REWARD_LINES)
POWER = make_synthetic.render(make_synthetic.POWER_LINES)
LOOT = {
    "kind": "loot", "game": "zeus", "boss_guess": "synthetic-boss",
    "rows": [{"text": "SYNTHETIC-RING X1", "name_guess": "synthetic-alpha", "item_grade": "영웅", "item_category": "장신구",
              "quantity": 1, "combat_power": None, "confidence": "sure"}],
}


def png_header(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))


class FakeDb:
    """The worker's psql runner: records each call, refuses with a code like the 065 functions do."""

    def __init__(self, refuse: str | None = None):
        self.refuse = refuse
        self.calls: list[tuple[str, dict]] = []

    def execute(self, sql: str, *, idempotent: bool = False, **params) -> None:
        self.calls.append((sql, params))
        if self.refuse and "screenshot_read_admit_worker" in sql:
            raise RuntimeError(f"ERROR:  {self.refuse}")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.settings = Settings(token=TOKEN, work_dir=self.dir / "work", model="api")
        self.env = {"GUILDOPS_SCREENSHOT_STORE_DIR": str(self.dir / "ss")}

    def tearDown(self):
        self.tmp.cleanup()

    def client(self, backend=None, store=None, settings=None):
        store = store if store is not None else SqliteJobStore(self.dir / "jobs.sqlite")
        options = {"backend": backend if backend is not None else ss.FakeBackend(LOOT), "env": self.env}
        return TestClient(create_app(settings or self.settings, store=store, screenshot_options=options))

    def body(self, image: bytes = REWARD, **extra) -> dict:
        return {"guild": "g-synth", "game": "zeus", "kind_hint": "loot", "roster_names": ROSTER, "user_id": USER,
                "media_type": "image/png", "image_b64": base64.b64encode(image).decode("ascii"), **extra}

    def post(self, client, body, token=TOKEN):
        headers = {"x-job-token": token} if token is not None else {}
        return client.post("/screenshot/read", json=body, headers=headers)

    def usage_rows(self) -> list[dict]:
        path = self.dir / "ss" / "model_usage.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


class AuthAndGuildTest(Base):
    def test_missing_or_wrong_token_is_refused_before_the_model(self):
        fake = ss.FakeBackend(LOOT)
        client = self.client(fake)
        self.assertEqual(self.post(client, self.body(), token=None).status_code, 401)
        self.assertEqual(self.post(client, self.body(), token="wrong").status_code, 401)
        unset = self.client(fake, settings=Settings(token="", work_dir=self.dir / "w2", model="api"))
        self.assertEqual(self.post(unset, self.body()).status_code, 503)
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.usage_rows(), [])

    def test_bad_guild_slug_and_game_are_refused(self):
        fake = ss.FakeBackend(LOOT)
        client = self.client(fake)
        for guild in ("../x", "g/other", "", "x" * 65):
            res = self.post(client, self.body(guild=guild))
            self.assertIn(res.status_code, (400, 422), guild)
        self.assertEqual(self.post(client, self.body(game="nope")).json()["detail"], "bad_game")
        self.assertEqual(self.post(client, self.body(kind_hint="approve_all")).json()["detail"], "bad_kind")
        self.assertEqual(fake.calls, [])

    def test_the_database_refuses_another_guild_game_or_a_non_operator_before_the_model(self):
        for code, status in (("unknown_guild", 404), ("game_mismatch", 400), ("not_operator", 403), ("unknown_user", 403)):
            fake = ss.FakeBackend(LOOT)
            db = FakeDb(refuse=code)
            res = self.post(self.client(fake, store=SimpleNamespace(db=db)), self.body())
            self.assertEqual((res.status_code, res.json()["detail"]), (status, code))
            self.assertEqual(fake.calls, [], code)
            self.assertFalse(any("usage_record" in sql for sql, _ in db.calls), code)
            admit = db.calls[0][1]
            self.assertEqual((admit["guild"], admit["game"], admit["usr"]), ("g-synth", "zeus", USER))

    def test_a_store_that_does_not_answer_is_503_not_a_read(self):
        class Down:
            def execute(self, *a, **k):
                raise OSError("psql: connection refused")

        fake = ss.FakeBackend(LOOT)
        res = self.post(self.client(fake, store=SimpleNamespace(db=Down())), self.body())
        self.assertEqual((res.status_code, res.json()["detail"]), (503, "store_unavailable"))
        self.assertEqual(fake.calls, [])


class ImageLimitTest(Base):
    def test_non_images_and_images_over_the_face_limits_never_reach_the_model(self):
        fake = ss.FakeBackend(LOOT)
        client = self.client(fake)
        cases = {
            "media_type_refused": b"%PDF-1.7 synthetic not an image",
            "image_too_large": REWARD + b"\0" * (ss.MAX_BYTES + 1 - len(REWARD)),
            "image_dimensions_refused": png_header(4097, 10),
        }
        for code, data in cases.items():
            res = self.post(client, self.body(image=data))
            self.assertEqual((res.status_code, res.json()["detail"]), (400, code))
        self.assertEqual(self.post(client, self.body(image=png_header(5000, 4000))).json()["detail"], "image_dimensions_refused")
        res = self.post(client, {**self.body(), "image_b64": "not base64 !!"})
        self.assertEqual(res.json()["detail"], "media_type_refused")
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.usage_rows(), [])

    def test_limits_match_the_face(self):
        limits = (ROOT / "product/face/lib/screenshot/limits.js").read_text(encoding="utf-8")
        self.assertIn("MAX_BYTES = 5 * 1024 * 1024", limits)
        self.assertIn("MAX_SIDE = 4096", limits)
        self.assertIn("MAX_PIXELS = 16_000_000", limits)
        self.assertEqual((ss.MAX_BYTES, ss.MAX_SIDE, ss.MAX_PIXELS), (5 * 1024 * 1024, 4096, 16_000_000))
        self.assertIn(f'SCREENSHOT_MODEL = "{ss.SCREENSHOT_MODEL}"', limits)

    def test_synthetic_images_are_pngs_within_the_limits(self):
        for image in (REWARD, POWER):
            self.assertEqual(ss.check_image(image), "image/png")


class ReadTest(Base):
    def test_fake_model_returns_the_parsed_result_and_writes_one_usage_row(self):
        fake = ss.FakeBackend(LOOT)
        res = self.post(self.client(fake), self.body())
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual((data["kind"], data["boss_guess"], data["rows"]), ("loot", "synthetic-boss", LOOT["rows"]))
        self.assertFalse(data["read_disabled"])
        self.assertEqual(data["usage"]["input_tokens"], 312)  # uncached 12 + cache read 300: the whole prompt
        self.assertEqual(data["usage"]["cache_read_tokens"], 300)
        self.assertEqual(data["usage"]["output_tokens"], 7)
        self.assertTrue(data["usage"]["logged"])
        rows = self.usage_rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["feature"], row["backend"], row["model"], row["guild"]), ("screenshot_read", "anthropic_api", "claude-haiku-5-5", "g-synth"))
        self.assertEqual((row["input_tokens"], row["output_tokens"], row["cache_read_tokens"], row["latency_ms"], row["ok"]), (312, 7, 300, 5, True))
        self.assertEqual(row["context_hash"], ss.load_pack().sha256["zeus"])
        dump = json.dumps(rows, ensure_ascii=False)
        for secret in ("synthetic-alpha", "SYNTHETIC", "iVBORw0KGgo", "지시"):
            self.assertNotIn(secret, dump)

    def test_the_database_store_writes_the_usage_row_through_065_with_counts_only(self):
        db = FakeDb()
        res = self.post(self.client(ss.FakeBackend(LOOT), store=SimpleNamespace(db=db)), self.body())
        self.assertEqual(res.status_code, 200, res.text)
        sqls = [sql for sql, _ in db.calls]
        self.assertIn("screenshot_read_admit_worker", sqls[0])
        self.assertIn("screenshot_usage_record_worker", sqls[1])
        params = db.calls[1][1]
        self.assertEqual((params["guild"], params["usr"], params["backend"], params["inp"], params["outp"], params["ok"]),
                         ("g-synth", USER, "anthropic_api", "312", "7", "true"))
        self.assertNotIn("synthetic-alpha", json.dumps(db.calls))
        self.assertNotIn(base64.b64encode(REWARD).decode()[:40], json.dumps(db.calls))

    def test_a_failed_model_call_is_a_logged_failure_and_an_empty_read(self):
        fake = ss.FakeBackend(ss.Read(ok=False, error_kind="http_529", usage={"input_tokens": 0}, latency_ms=9, model="claude-haiku-5-5"))
        data = self.post(self.client(fake), self.body()).json()
        self.assertEqual((data["kind"], data["rows"], data["error_kind"]), ("unknown", [], "http_529"))
        row = self.usage_rows()[0]
        self.assertEqual((row["ok"], row["error_kind"]), (False, "http_529"))

    def test_no_key_means_reading_is_off_no_call_and_no_row(self):
        settings = Settings(token=TOKEN, work_dir=self.dir / "work", model="api")
        app = create_app(settings, store=SqliteJobStore(self.dir / "j.sqlite"), screenshot_options={"env": self.env})
        data = self.post(TestClient(app), self.body()).json()
        self.assertTrue(data["read_disabled"])
        self.assertEqual(data["error_kind"], "read_disabled")
        self.assertEqual(self.usage_rows(), [])
        self.assertEqual(ss.backend_name(settings, {"ANTHROPIC_API_KEY": "x"}), "api")
        self.assertEqual(ss.backend_name(Settings(model="local"), {"ANTHROPIC_API_KEY": "x"}), "none")

    def test_the_prompt_is_the_pack_and_the_image_never_lands_in_the_work_folder(self):
        fake = ss.FakeBackend(LOOT)
        self.post(self.client(fake), self.body(image=POWER, kind_hint="combat_power"))
        call = fake.calls[0]
        pack = ss.load_pack()
        self.assertTrue(call["prompt"].startswith("## 지시 (모델에게 그대로 준다)"))
        self.assertIn(pack.instruction, call["prompt"])
        self.assertIn('"game":"zeus"', call["prompt"])
        self.assertIn("Roster names: " + json.dumps(ROSTER, separators=(",", ":")), call["prompt"])
        self.assertIn("Kind hint: combat_power.", call["prompt"])
        self.assertEqual((call["bytes"], call["media_type"]), (len(POWER), "image/png"))
        self.assertNotIn("minimum", json.dumps(call["schema"]))
        for path in self.dir.rglob("*"):
            if path.is_file():
                blob = path.read_bytes()
                self.assertNotIn(POWER[16:64], blob, str(path))
                self.assertNotIn(base64.b64encode(POWER)[:40], blob, str(path))

    def test_per_guild_rate_limit(self):
        limits = ss.Limits(self.dir / "lim", turns_per_minute=1, daily_tokens=10**9)
        app = create_app(self.settings, store=SqliteJobStore(self.dir / "r.sqlite"),
                         screenshot_options={"backend": ss.FakeBackend(LOOT), "env": self.env, "limits": limits})
        client = TestClient(app)
        self.assertEqual(self.post(client, self.body()).status_code, 200)
        res = self.post(client, self.body())
        self.assertEqual((res.status_code, res.json()["detail"]), (429, "screenshot_rate_limited"))


class ApiBackendTest(unittest.TestCase):
    """The Anthropic call with a stand-in client: image + pack prompt + schema as structured output."""

    class Client:
        def __init__(self, text: str, stop_reason: str = "end_turn"):
            self.text, self.stop_reason, self.kwargs = text, stop_reason, None
            self.messages = self

        async def create(self, **kwargs):
            self.kwargs = kwargs
            usage = SimpleNamespace(input_tokens=40, output_tokens=60, cache_read_input_tokens=0, cache_creation_input_tokens=1500)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], usage=usage,
                                   model="claude-haiku-5-5", stop_reason=self.stop_reason)

    def run_read(self, client):
        backend = ss.ApiBackend(client=client)
        pack = ss.load_pack()
        prompt = ss.build_prompt(pack, "zeus", ROSTER, "loot")
        return asyncio.run(backend.read(image=REWARD, media_type="image/png", prompt=prompt, schema=ss.api_schema(pack.schema)))

    def test_request_carries_the_image_prompt_and_schema(self):
        client = self.Client(json.dumps(LOOT, ensure_ascii=False))
        read = self.run_read(client)
        self.assertTrue(read.ok)
        self.assertEqual(read.output, LOOT)
        kw = client.kwargs
        self.assertEqual(kw["model"], "claude-haiku-5-5")
        image, text = kw["messages"][0]["content"]
        self.assertEqual(image["source"], {"type": "base64", "media_type": "image/png", "data": base64.b64encode(REWARD).decode()})
        self.assertIn("Read the attached image.", text["text"])
        schema = kw["output_config"]["format"]
        self.assertEqual(schema["type"], "json_schema")
        dumped = json.dumps(schema["schema"])
        for bad in ("$schema", "minimum", '"type": ["'):
            self.assertNotIn(bad, dumped)
        self.assertFalse(schema["schema"]["additionalProperties"])
        self.assertEqual(token := ss.token_counts(read.usage)["input_tokens"], 1540, token)

    def test_refusal_and_unparseable_answers_are_failures(self):
        self.assertEqual(self.run_read(self.Client("{}", stop_reason="refusal")).error_kind, "refusal")
        self.assertEqual(self.run_read(self.Client("not json")).error_kind, "parse_failed")
        self.assertEqual(self.run_read(self.Client('{"kind": "approve", "rows": []}')).error_kind, "parse_failed")


@unittest.skipUnless(os.environ.get("GUILDOPS_V07_LOCAL_DSN"), "needs a throwaway local Postgres with 001-065")
class PostgresTest(Base):
    """065 through the worker's own psql runner and role: synthetic guilds g-zeus (zeus) and g-hit (hit2) of 003."""

    OPERATOR = "cccccccc-0001-4000-8000-000000000001"
    APPROVER = "cccccccc-0001-4000-8000-000000000002"

    def store(self):
        from jobserver.pgstore import PostgresJobStore, PsqlRunner

        dsn = os.environ.get("GUILDOPS_V07_WORKER_DSN") or os.environ["GUILDOPS_V07_LOCAL_DSN"]
        return PostgresJobStore(PsqlRunner(dsn, local_only=True))

    def count(self, guild: str) -> int:
        from jobserver.pgstore import PsqlRunner

        rows = PsqlRunner(os.environ["GUILDOPS_V07_LOCAL_DSN"], local_only=True).rows(
            "select coalesce(json_agg(t), '[]') from (select 1 from guildops_v07.model_usage_logs l "
            "join guildops_v07.guilds g on g.id = l.guild_id where g.slug = :'guild' and l.feature = 'screenshot_read') t", guild=guild)
        return len(rows)

    def test_operator_reads_and_one_row_is_written_others_are_refused_before_the_model(self):
        store = self.store()
        before = self.count("g-zeus")
        fake = ss.FakeBackend(LOOT)
        client = self.client(fake, store=store)
        res = self.post(client, self.body(guild="g-zeus", user_id=self.OPERATOR))
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["usage"]["logged"])
        self.assertEqual(self.count("g-zeus"), before + 1)
        for body, want in (
            (self.body(guild="g-zeus", user_id=self.APPROVER), (403, "not_operator")),
            (self.body(guild="g-hit", user_id=self.OPERATOR), (400, "game_mismatch")),
            (self.body(guild="g-nowhere", user_id=self.OPERATOR), (404, "unknown_guild")),
            (self.body(guild="g-zeus", user_id="dddddddd-0001-4000-8000-000000000999"), (403, "unknown_user")),
        ):
            res = self.post(client, body)
            self.assertEqual((res.status_code, res.json()["detail"]), want)
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(self.count("g-zeus"), before + 1)


class PackAndModalTest(unittest.TestCase):
    def test_pack_is_the_feature_pack_and_is_in_the_modal_image(self):
        pack = ss.load_pack()
        self.assertEqual(set(pack.profiles), {"zeus", "lordsnine", "hit2"})
        for game, profile in pack.profiles.items():
            self.assertEqual(profile["game"], game)
        readme = (ss.PACK_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn(pack.instruction, readme)
        rel = ss.PACK_DIR.relative_to(ROOT).as_posix()
        self.assertTrue(any(rel == src or rel.startswith(src + "/") for src, _ in modal_app.MOUNTS), rel)

    def test_the_face_bundle_is_the_same_pack(self):
        generated = (ROOT / "product/face/lib/screenshot/pack.generated.js").read_text(encoding="utf-8")
        for name in ("README.md", "schema.json", "games/zeus.json"):
            text = (ss.PACK_DIR / name).read_text(encoding="utf-8")
            self.assertIn(json.dumps(text, ensure_ascii=False)[1:200], generated, name)


if __name__ == "__main__":
    unittest.main()
