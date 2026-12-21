"""POST /assistant/step (plan 24): role pack, lookups, answer checks, daily turns.

Synthetic guild and amounts only. No workbook is read.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(HERE.parent), str(ROOT)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from fastapi.testclient import TestClient  # noqa: E402

from jobserver import assistant as asst  # noqa: E402
from jobserver import chat as chat_mod  # noqa: E402
from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings  # noqa: E402

TOKEN = "synthetic-test-token"
PACK = asst.load_role_pack()
GUILD = "synthetic-zeus-alpha"


def lookup_then_amount(system, messages):
    if any("<lookup_result" in (m.get("content") or "") for m in messages):
        return "3주 전 7일 입출금은 10,500이에요. 은행관리 › 입출금 기준이에요."
    return "[[조회: area=bank tab=ledger period=7d weeks_ago=3]]"


class AssistantRouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.settings = Settings(token=TOKEN, work_dir=base / "pipeline", upload_roots=[base / "up"], model="none")
        self.store = SqliteJobStore(base / "jobs.sqlite")
        self.chat_dir = base / "chat"
        self.env = {"GUILDOPS_CHAT_STORE_DIR": str(self.chat_dir)}

    def tearDown(self):
        self.tmp.cleanup()

    def client(self, backend, env=None):
        options = {"backend": backend, "pack": PACK, "env": {**self.env, **(env or {})}}
        return TestClient(create_app(self.settings, store=self.store, assistant_options=options, chat_options={"env": options["env"]}))

    def body(self, text="3주 전 입출금 줄 찾아줘", **extra):
        payload = {
            "guild": GUILD,
            "role": "member",
            "user_key": "user-synth-1",
            "step": 0,
            "today": "2026-12-19",
            "messages": [{"role": "user", "content": text}],
        }
        payload.update(extra)
        return payload

    def post(self, client, body):
        return client.post("/assistant/step", json=body, headers={"x-job-token": TOKEN})

    def test_member_lookup_then_answer(self):
        fake = chat_mod.FakeBackend(lookup_then_amount)
        client = self.client(fake)
        first = self.post(client, self.body())
        self.assertEqual(first.status_code, 200, first.text)
        data = first.json()
        self.assertEqual(data["kind"], "lookup")
        self.assertEqual(data["lookups"], [{"area": "bank", "tab": "ledger", "period": "7d", "weeks_ago": 3}])
        self.assertEqual(data["say"], "확인해볼게요.")
        second = self.post(client, self.body(step=1, messages=[
            {"role": "user", "content": "3주 전 입출금 줄 찾아줘"},
            {"role": "assistant", "content": "[[조회: area=bank tab=ledger period=7d weeks_ago=3]]"},
            {"role": "user", "content": '<lookup_result n="1" area="bank" tab="ledger" period="7d" start="2026-11-28" end="2026-12-04">{"lines":[{"amount":"10,500"}]}</lookup_result>'},
        ]))
        self.assertEqual(second.status_code, 200, second.text)
        answered = second.json()
        self.assertEqual(answered["kind"], "answer")
        self.assertIsNone(answered["check"])
        self.assertIn("10,500", answered["text"])

    def test_lookup_outside_role_dropped(self):
        fake = chat_mod.FakeBackend(
            "[[조회: area=bank tab=checks period=7d weeks_ago=0]] "
            "[[조회: area=memo tab=- period=7d weeks_ago=0]] "
            "[[조회: area=source tab=roster period=7d weeks_ago=0]]"
        )
        res = self.post(self.client(fake), self.body())
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["kind"], "answer")
        self.assertEqual(data["check"], "lookup_refused")
        self.assertEqual(data["text"], PACK.boundary["safe_sentence"])

    def test_stray_number_blocked(self):
        fake = chat_mod.FakeBackend("입출금은 98,765이에요.")
        res = self.post(self.client(fake), self.body(step=1, messages=[
            {"role": "user", "content": "입출금 얼마야?"},
            {"role": "user", "content": '<lookup_result n="1">{"lines":[{"amount":"10,500"}]}</lookup_result>'},
        ]))
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["kind"], "answer")
        self.assertEqual(data["check"], "stray_number")
        self.assertEqual(data["text"], PACK.boundary["safe_sentence"])

    def test_action_claim_blocked(self):
        fake = chat_mod.FakeBackend("승인해 드렸어요")
        res = self.post(self.client(fake), self.body())
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["check"], "action_claim")
        self.assertEqual(data["text"], PACK.boundary["safe_sentence"])

    def test_refusal_sentence_passes(self):
        fake = chat_mod.FakeBackend(PACK.boundary["refusal_sentence"])
        res = self.post(self.client(fake), self.body("날씨 어때?"))
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["kind"], "answer")
        self.assertIsNone(data["check"])
        self.assertEqual(data["text"], PACK.boundary["refusal_sentence"])

    def test_daily_turns_per_role(self):
        fake = chat_mod.FakeBackend("이 기간 반영된 내 몫은 없어요.")
        client = self.client(fake, env={"GUILDOPS_ASSISTANT_DAILY_MEMBER": "2"})
        self.assertEqual(self.post(client, self.body()).status_code, 200)
        self.assertEqual(self.post(client, self.body()).status_code, 200)
        third = self.post(client, self.body())
        self.assertEqual(third.status_code, 429)
        self.assertEqual(third.json()["detail"], "assistant_daily_spent")
        self.assertEqual(third.json()["limit"], 2)
        step1 = self.post(client, self.body(step=1))
        self.assertEqual(step1.status_code, 200, step1.text)
        other = self.post(client, self.body(user_key="user-synth-2"))
        self.assertEqual(other.status_code, 200, other.text)

    def test_question_too_long(self):
        res = self.post(self.client(chat_mod.FakeBackend("ok")), self.body("가" * 301))
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"], "question_too_long")

    def test_last_step_no_lookup(self):
        fake = chat_mod.FakeBackend("[[조회: area=bank tab=ledger period=7d weeks_ago=0]]")
        res = self.post(self.client(fake), self.body(step=2))
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["kind"], "answer")
        self.assertEqual(data["check"], "lookup_exhausted")
        self.assertEqual(data["text"], PACK.boundary["safe_sentence"])
        self.assertIn("이번에는 조회하지 말고", fake.calls[-1]["system"])

    def test_system_prompt_role_sections(self):
        fake = chat_mod.FakeBackend("내 은행 잔액은 조회 결과에 있어요.")
        res = self.post(self.client(fake), self.body())
        self.assertEqual(res.status_code, 200, res.text)
        system = fake.calls[0]["system"]
        self.assertNotIn("## approver", system)
        self.assertNotIn("너는 승인자를 돕는다", system)
        self.assertIn("## member", system)
        blob = system.rsplit("<assistant_context>", 1)[1].split("</assistant_context>", 1)[0]
        ctx = json.loads(blob)
        self.assertEqual(ctx["lookups"], PACK.boundary["roles"]["member"]["lookups"])
        self.assertEqual(ctx["role"], "member")
        self.assertEqual(ctx["today"], "2026-12-19")
        self.assertNotIn("data", ctx)

    def test_model_off(self):
        res = self.post(self.client(None), self.body())
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["kind"], "answer")
        self.assertEqual(data["check"], "model_off")
        self.assertEqual(data["text"], PACK.boundary["model_off_sentence"])


class PackHelpersTest(unittest.TestCase):
    def test_load_pack_hash_matches_chat_guard_style(self):
        self.assertEqual(PACK.version, "role-assistant-norms-v1")
        self.assertRegex(PACK.sha256, r"^[0-9a-f]{64}$")
        self.assertEqual(PACK.sha256, asst.load_role_pack().sha256)
        self.assertIn("member", PACK.norms_by_role)
        self.assertIn("approver", PACK.norms_by_role)
        self.assertIn("operator", PACK.norms_by_role)

    def test_home_tab_none_aliases(self):
        rest, lookups = asst.parse_lookups("[[조회: area=home tab=- period=7d weeks_ago=0]]", PACK, "member")
        self.assertEqual(lookups, [{"area": "home", "tab": None, "period": "7d", "weeks_ago": 0}])
        _, again = asst.parse_lookups("[[조회: area=home tab=none period=1d weeks_ago=1]]", PACK, "member")
        self.assertEqual(again[0]["tab"], None)
        self.assertEqual(again[0]["period"], "1d")
