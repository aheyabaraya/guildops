"""Anthropic API runner: schema-forced output, allowlist gate, usage rows, failures become issues.

A fake client stands in for the API. No key, no network.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import anthropic
    import httpx
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run bin/ax-pipeline test")

from pipeline import models, run_pipeline  # noqa: E402
from pipeline.models import AnthropicJsonRunner, UsageMeter, api_schema  # noqa: E402
from pipeline.prompt_guard import guard_prompt, payload_violations  # noqa: E402
from pipeline.test_graph import GUILD, simple_book  # noqa: E402
from service.triage_model import PROMPT_SEPARATOR, ModelTriageError, schema_text  # noqa: E402

SCHEMA = json.loads(schema_text())


def proposals_for(prompt: str) -> dict:
    _head, _sep, tail = prompt.partition(PROMPT_SEPARATOR)
    items = []
    for item in json.loads(tail):
        if item.get("money_chain") or item.get("money_candidate"):
            items.append({"id": item["id"], "decision": "keep", "slot": "bank.settlements", "feature": None, "part": None, "reason": "model"})
        else:
            items.append({"id": item["id"], "decision": "discard", "slot": None, "feature": None, "part": None, "reason": "scratch"})
    return {"items": items}


class FakeMessages:
    def __init__(self, owner):
        self.owner = owner

    def create(self, **kwargs):
        self.owner.calls.append(kwargs)
        if self.owner.error is not None:
            raise self.owner.error
        prompt = kwargs["messages"][0]["content"]
        body = self.owner.body if self.owner.body is not None else json.dumps(proposals_for(prompt))
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=body)],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=80, cache_read_input_tokens=0, cache_creation_input_tokens=0),
            model="claude-haiku-5-5",
            stop_reason=self.owner.stop_reason,
        )


class FakeClient:
    def __init__(self, *, error=None, body=None, stop_reason="end_turn"):
        self.calls = []
        self.error = error
        self.body = body
        self.stop_reason = stop_reason
        self.messages = FakeMessages(self)


class ModelRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        models.CLIENT_OVERRIDE["client"] = None
        self.tmp.cleanup()

    def request(self, xlsx: Path, **extra) -> dict:
        base = {
            "guild": GUILD,
            "game": "zeus",
            "workbook_ref": str(xlsx),
            "model": "api",
            "work_dir": str(self.dir / "work"),
            "model_cache_dir": str(self.dir / "cache"),
            "review_store": str(self.dir / "reviews"),
        }
        base.update(extra)
        return base

    def test_api_mode_forces_schema_and_applies_proposals(self):
        client = FakeClient()
        models.CLIENT_OVERRIDE["client"] = client
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        self.assertEqual(len(client.calls), 1)
        sent = client.calls[0]
        self.assertEqual(sent["model"], "claude-haiku-5-5")
        fmt = sent["output_config"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertNotIn("minLength", json.dumps(fmt["schema"]))
        self.assertNotIn("tool_choice", sent)
        self.assertEqual(result["cost"]["calls"], 1)
        self.assertEqual(result["cost"]["input_tokens"], 1200)
        self.assertGreater(result["cost"]["cost_usd"], 0)
        binding = json.loads((self.dir / "work" / GUILD / "runs" / result["run_id"] / "service_binding.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item.get("proposed_by") == "model" for item in binding["items"]))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])

    def test_usage_row_has_model_usage_log_fields_and_no_content(self):
        models.CLIENT_OVERRIDE["client"] = FakeClient()
        run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        rows = [json.loads(line) for line in (self.dir / "work" / GUILD / "model_usage.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            set(row),
            {"feature", "backend", "model", "guild_id", "user_id", "input_tokens", "output_tokens",
             "cache_read_tokens", "cache_write_tokens", "cost_usd", "latency_ms", "ok", "error_kind"},
        )
        self.assertEqual(row["backend"], "anthropic_api")
        self.assertEqual(row["feature"], "mapping")
        self.assertTrue(row["ok"])
        self.assertNotIn("SynthXYZ", json.dumps(row, ensure_ascii=False))

    def test_same_input_second_run_reuses_cached_output(self):
        client = FakeClient()
        models.CLIENT_OVERRIDE["client"] = client
        xlsx = simple_book(self.dir / "b.xlsx", tab="SynthXYZ")
        run_pipeline(self.request(xlsx))
        second = run_pipeline(self.request(xlsx))
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(second["cost"]["calls"], 0)
        self.assertEqual(second["cost"]["cache_hits"], 1)

    def test_api_error_is_model_failed_issue_and_rules_remain(self):
        error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid/v1/messages"))
        models.CLIENT_OVERRIDE["client"] = FakeClient(error=error)
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        self.assertNotEqual(result["status"], "failed")
        self.assertIn("model_failed", result["issue_summary"]["by_kind"])
        failed = [row for row in result["issues"] if row["kind"] == "model_failed"]
        self.assertEqual(failed[0]["retry"], True)
        self.assertFalse(result["confirmed_hash"])

    def test_refusal_or_truncation_is_model_failure(self):
        for stop in ("refusal", "max_tokens"):
            models.CLIENT_OVERRIDE["client"] = FakeClient(stop_reason=stop)
            result = run_pipeline(self.request(simple_book(self.dir / f"{stop}.xlsx", tab="SynthXYZ"), model_cache_dir=str(self.dir / stop)))
            self.assertIn("model_failed", result["issue_summary"]["by_kind"], stop)

    def test_out_of_list_proposal_is_rejected_not_applied(self):
        body = json.dumps({"items": [{"id": "i0001", "decision": "keep", "slot": "made.up", "feature": None, "part": None, "reason": "x"}]})
        models.CLIENT_OVERRIDE["client"] = FakeClient(body=body)
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        self.assertIn("model_rejected", result["issue_summary"]["by_kind"])
        self.assertNotEqual(result["status"], "confirmed")

    def test_runner_refuses_prompt_with_non_vocab_label_before_sending(self):
        client = FakeClient()
        meter = UsageMeter()
        runner = AnthropicJsonRunner(SCHEMA, client=client, meter=meter)
        payload = [{"id": "i0001", "type": "tab", "tab": "홍길동 작업시트", "headers": ["분배"]}]
        prompt = f"context\n{PROMPT_SEPARATOR}\n{json.dumps(payload, ensure_ascii=False)}\n"
        with self.assertRaises(ModelTriageError) as caught:
            runner(prompt)
        self.assertEqual(caught.exception.code, "prompt_guard")
        self.assertEqual(client.calls, [])

    def test_guard_accepts_masked_and_vocab_labels_and_refuses_raw_names(self):
        ok = [{"id": "i0001", "type": "family", "tab": "[가림] 작업시트", "headers": ["([가림])", "분배 다이아", "[숫자]주차 정산내역"],
               "functions": ["SUMIFS"], "tab_kind": "calc", "placement": {"slot": "bank.settlements"}, "money_chain": True}]
        self.assertEqual(payload_violations(ok), [])
        self.assertTrue(payload_violations([{"id": "i0001", "headers": ["Hero123"]}]))
        self.assertTrue(payload_violations([{"id": "i0001", "note": "자유 문장"}]))
        self.assertTrue(payload_violations([{"id": "i0001", "r1c1": "='홍길동'!R1C1"}]))
        self.assertTrue(payload_violations([{"id": "i0001", "r1c1": "=Sheet1!R1C1"}]))
        self.assertEqual(payload_violations([{"id": "i0001", "r1c1": "=SUM(T3!R1C1:R2C1)"}]), [])
        with self.assertRaises(ModelTriageError):
            guard_prompt("no separator")

    def test_api_schema_spells_nullable_enum_as_anyof(self):
        out = api_schema(SCHEMA)
        slot = out["properties"]["items"]["items"]["properties"]["slot"]
        self.assertIn("anyOf", slot)
        self.assertNotIn(None, slot["anyOf"][0]["enum"])
        reason = out["properties"]["items"]["items"]["properties"]["reason"]
        self.assertEqual(reason, {"anyOf": [{"type": "string"}, {"type": "null"}]})
        self.assertNotIn("$defs", out)


if __name__ == "__main__":
    unittest.main()
