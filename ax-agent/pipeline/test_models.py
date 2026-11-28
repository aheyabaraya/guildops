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
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import models, run_pipeline  # noqa: E402
from pipeline.models import AnthropicJsonRunner, UsageMeter, api_schema  # noqa: E402
from pipeline.prompt_guard import guard_prompt, payload_violations  # noqa: E402
from pipeline.test_graph import GUILD, simple_book  # noqa: E402
from product.service.triage_model import PROMPT_SEPARATOR, ModelTriageError, schema_text  # noqa: E402

from pipeline.review_model import EVIDENCE as REVIEW_EVIDENCE, sanitize_shape  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

SCHEMA = json.loads(schema_text())
PRIVATE_TAB = "SYNTH_PRIVATE_합성탭"


def money_book(path: Path) -> Path:
    write_xlsx(path, [{"name": "SynthXYZ", "cells": [
        {"r": "A1", "t": "str", "v": "분배"}, {"r": "A2", "v": "10"}, {"r": "A3", "v": "20"},
        {"r": "B2", "f": "SUM(A2:A3)", "v": "30"}, {"r": "C2", "f": "TRUNC(B2/3)", "v": "10"}]}])
    return path


def cross_book(path: Path) -> Path:
    write_xlsx(path, [
        {"name": PRIVATE_TAB, "cells": [{"r": "A1", "t": "str", "v": "합계"}, {"r": "A2", "v": "5"}]},
        {"name": "SynthXYZ", "cells": [{"r": "A1", "t": "str", "v": "분배"},
                                        {"r": "B2", "f": f"'{PRIVATE_TAB}'!A2*2", "v": "10"}]},
    ])
    return path


REVIEW_MARK = "work_units/agent_review.md"


def kind_of(prompt: str) -> str:
    return "review" if REVIEW_MARK in prompt.partition(PROMPT_SEPARATOR)[0] else "triage"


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
        system = kwargs.get("system")
        context = system[-1]["text"] if isinstance(system, list) else ""
        prompt = f"{context}\n{PROMPT_SEPARATOR}\n{kwargs['messages'][0]['content']}\n" if context else kwargs["messages"][0]["content"]
        kind = kind_of(prompt)
        self.owner.kinds.append(kind)
        if self.owner.responder is not None:
            body = json.dumps(self.owner.responder(prompt, kind))
        elif self.owner.body is not None:
            body = self.owner.body
        else:
            body = json.dumps(proposals_for(prompt) if kind == "triage" else {"items": []})
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=body)],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=80, cache_read_input_tokens=0, cache_creation_input_tokens=0),
            model=kwargs["model"],
            stop_reason=self.owner.stop_reason,
        )


class FakeClient:
    def __init__(self, *, error=None, body=None, stop_reason="end_turn", responder=None):
        self.calls = []
        self.kinds = []
        self.responder = responder
        self.error = error
        self.body = body
        self.stop_reason = stop_reason
        self.messages = FakeMessages(self)
        self.beta = SimpleNamespace(messages=self.messages)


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
        self.assertEqual(client.kinds, ["triage", "review"])
        sent = client.calls[0]
        self.assertEqual(sent["model"], models.profile(None)[0])
        if sent["model"] in models.FALLBACK_MODELS:
            self.assertEqual(sent["betas"], [models.FALLBACK_BETA])
            self.assertEqual(sent["fallbacks"], "default")
        fmt = sent["output_config"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertNotIn("minLength", json.dumps(fmt["schema"]))
        self.assertNotIn("tool_choice", sent)
        # context pack is a cached system block; the user turn is only the sheet payload
        self.assertEqual(sent["system"][-1]["cache_control"], {"type": "ephemeral"})
        self.assertIn("work_units/feature_split.md", sent["system"][-1]["text"])
        self.assertTrue(sent["messages"][0]["content"].startswith("["))
        self.assertEqual(result["cost"]["calls"], 2)
        self.assertEqual(result["cost"]["input_tokens"], 2400)
        self.assertGreater(result["cost"]["cost_usd"], 0)
        binding = json.loads((self.dir / "work" / GUILD / "runs" / result["run_id"] / "service_binding.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item.get("proposed_by") == "model" for item in binding["items"]))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])

    def test_usage_row_has_model_usage_log_fields_and_no_content(self):
        models.CLIENT_OVERRIDE["client"] = FakeClient()
        run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        rows = [json.loads(line) for line in (self.dir / "work" / GUILD / "model_usage.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 2)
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
        first = run_pipeline(self.request(xlsx))
        # Another guild folder, same model cache and review store: no new call, same result.
        second = run_pipeline(self.request(xlsx, work_dir=str(self.dir / "work2")))
        self.assertEqual(client.kinds, ["triage", "review"])
        self.assertEqual(second["cost"]["calls"], 0)
        self.assertEqual(second["review_source"], "stored")
        self.assertEqual(second["confirmed_hash"], first["confirmed_hash"])
        # Same guild, same bytes: nothing reloaded, nothing called.
        third = run_pipeline(self.request(xlsx))
        self.assertEqual(third["status"], "unchanged")
        self.assertEqual(client.kinds, ["triage", "review"])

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

    def test_review_model_resolves_unresolved_and_confirms(self):
        def responder(prompt, kind):
            if kind == "triage":
                return {"items": []}  # model adds nothing: rules leave the tab unresolved
            items = []
            for item in json.loads(prompt.partition(PROMPT_SEPARATOR)[2]):
                if item["decision"] == "unresolved":
                    self.assertIn("formula_shape", REVIEW_EVIDENCE)
                    items.append({"id": item["id"], "decision": "keep", "slot": "memo", "feature": None,
                                  "part": None, "reason": "agent_review", "evidence": ["header", "tab_kind"]})
            return {"items": items}

        models.CLIENT_OVERRIDE["client"] = FakeClient(responder=responder)
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        self.assertEqual(result["review_source"], "model")
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        log = json.loads(next((self.dir / "work" / GUILD / "packets" / GUILD).glob("review-*.json")).read_text(encoding="utf-8"))
        self.assertEqual(log["actor"], "agent-review")
        self.assertTrue(log["changes"])
        self.assertEqual(log["changes"][0]["before"]["decision"], "unresolved")

    def test_review_model_cannot_discard_money_or_invent_values(self):
        def responder(prompt, kind):
            if kind == "triage":
                return {"items": []}
            items = []
            for item in json.loads(prompt.partition(PROMPT_SEPARATOR)[2]):
                if item["money_chain"] or item["money_candidate"]:
                    items.append({"id": item["id"], "decision": "discard", "slot": None, "feature": None,
                                  "part": None, "reason": "scratch", "evidence": ["money_flag"]})
                else:
                    items.append({"id": item["id"], "decision": "keep", "slot": "made.up", "feature": None,
                                  "part": None, "reason": "x", "evidence": []})
            return {"items": items}

        models.CLIENT_OVERRIDE["client"] = FakeClient(responder=responder)
        result = run_pipeline(self.request(money_book(self.dir / "m.xlsx")))
        self.assertIn("model_rejected", result["issue_summary"]["by_kind"])
        self.assertNotEqual(result["status"], "confirmed")
        review = json.loads((self.dir / "work" / GUILD / "runs" / result["run_id"] / "review.json").read_text(encoding="utf-8"))
        self.assertEqual(review["changes"], [])

    def test_review_prompt_has_raw_tab_label_but_no_names_in_shapes(self):
        prompts = []

        def responder(prompt, kind):
            prompts.append((kind, prompt))
            return {"items": []}

        models.CLIENT_OVERRIDE["client"] = FakeClient(responder=responder)
        run_pipeline(self.request(cross_book(self.dir / "c.xlsx")))
        review_prompt = next(prompt for kind, prompt in prompts if kind == "review")
        payload = json.loads(review_prompt.partition(PROMPT_SEPARATOR)[2])
        self.assertIn(PRIVATE_TAB, {item["tab"] for item in payload})
        shapes = [shape for item in payload for shape in item["shapes"]]
        self.assertTrue(any("T1!" in shape for shape in shapes), shapes)
        self.assertFalse(any(PRIVATE_TAB in shape for shape in shapes))
        self.assertEqual(payload_violations(payload), [])
    def test_review_model_failure_leaves_run_unconfirmed_with_issue(self):
        def responder(prompt, kind):
            if kind == "review":
                raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))
            return {"items": []}

        class Raising(FakeClient):
            pass

        client = Raising(responder=None)

        def create(**kwargs):
            if "work_units/agent_review.md" in kwargs["system"][-1]["text"]:
                raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))
            client.responder = lambda p, k: {"items": []}
            return FakeMessages(client).create(**kwargs)

        client.messages = SimpleNamespace(create=create)
        client.beta = SimpleNamespace(messages=client.messages)
        models.CLIENT_OVERRIDE["client"] = client
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        codes = [row["code"] for row in result["issues"] if row["kind"] == "model_failed"]
        self.assertIn("review:runner", codes)
        self.assertEqual(result["review_source"], "missing")
        self.assertEqual(result["status"], "needs_review")

    def test_runner_refuses_prompt_with_free_text_before_sending(self):
        client = FakeClient()
        meter = UsageMeter()
        runner = AnthropicJsonRunner(SCHEMA, client=client, meter=meter)
        payload = [{"id": "i0001", "type": "tab", "tab": "홍길동 정산", "headers": ["분배"], "cell_value": "SYNTH 1500"}]
        prompt = f"context\n{PROMPT_SEPARATOR}\n{json.dumps(payload, ensure_ascii=False)}\n"
        with self.assertRaises(ModelTriageError) as caught:
            runner(prompt)
        self.assertEqual(caught.exception.code, "prompt_guard")
        self.assertEqual(client.calls, [])
    def test_guard_lets_labels_through_and_refuses_other_free_text(self):
        ok = [{"id": "i0001", "type": "family", "tab": "홍길동 정산", "headers": ["Hero123", "분배 다이아", "멸공 3주차"],
               "functions": ["SUMIFS"], "tab_kind": "calc", "placement": {"slot": "bank.settlements"}, "money_chain": True}]
        self.assertEqual(payload_violations(ok), [])
        self.assertTrue(payload_violations([{"id": "i0001", "headers": ["두 줄\n머리글"]}]))
        self.assertTrue(payload_violations([{"id": "i0001", "tab": "가" * 61}]))
        self.assertTrue(payload_violations([{"id": "i0001", "note": "자유 문장"}]))
        self.assertTrue(payload_violations([{"id": "i0001", "value": "1500"}]))
        self.assertTrue(payload_violations([{"id": "i0001", "r1c1": "='홍길동'!R1C1"}]))
        self.assertTrue(payload_violations([{"id": "i0001", "r1c1": "=Sheet1!R1C1"}]))
        self.assertEqual(payload_violations([{"id": "i0001", "r1c1": "=SUM(T3!R1C1:R2C1)"}]), [])
        with self.assertRaises(ModelTriageError):
            guard_prompt("no separator")
    def test_sanitize_shape_turns_tab_names_into_positions(self):
        positions = {"합성 탭": 1, "Sheet2": 2}
        self.assertEqual(sanitize_shape("='합성 탭'!R1C1+Sheet2!R2C2", positions), "=T1!R1C1+T2!R2C2")
        self.assertEqual(sanitize_shape("=Unknown!R1C1", positions), "=T0!R1C1")
        self.assertIsNone(sanitize_shape("=R1C1&\"이름\"", positions))

    def test_profiles_pick_model_and_effort_for_api_and_cli(self):
        client = FakeClient()
        models.CLIENT_OVERRIDE["client"] = client
        run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ"), model_profile="opus-low"))
        self.assertEqual({call["model"] for call in client.calls}, {"claude-opus-5-5"})
        self.assertEqual({call["output_config"]["effort"] for call in client.calls}, {"low"})
        seen = []

        def fake_cli(prompt):
            seen.append(prompt)
            return json.dumps({"structured_output": {"items": []}, "usage": {"input_tokens": 10, "output_tokens": 2}, "modelUsage": {"claude-sonnet-5-5": {}}})

        models.CLI_OVERRIDE["cli"] = fake_cli
        try:
            result = run_pipeline(self.request(simple_book(self.dir / "c.xlsx", tab="SynthXYZ"), model="local", model_cache_dir=str(self.dir / "cli-cache"), work_dir=str(self.dir / "cli-work")))
        finally:
            models.CLI_OVERRIDE["cli"] = None
        # classification once; the review leaves the item unresolved, so it is asked twice more (D88)
        self.assertEqual(len(seen), 4)
        self.assertEqual(result["cost"]["calls"], 4)
        self.assertEqual(result["retries"].get("human_packet"), 2)
        self.assertNotEqual(result["status"], "confirmed")

    def test_review_retry_feeds_back_and_stops_after_two_retries(self):
        replies = []

        def responder(prompt, kind):
            if kind == "triage":
                return {"items": []}
            payload = json.loads(prompt.partition(PROMPT_SEPARATOR)[2])
            replies.append(sorted({item.get("feedback") for item in payload if item.get("feedback")}))
            items = []
            for item in payload:
                if item["decision"] == "unresolved":
                    if len(replies) == 1:  # first answer: an out-of-list slot (refused by the server check)
                        items.append({"id": item["id"], "decision": "keep", "slot": "made.up", "feature": None, "part": None, "reason": "x", "evidence": []})
                    else:  # after feedback: a valid answer
                        items.append({"id": item["id"], "decision": "keep", "slot": "memo", "feature": None, "part": None, "reason": "agent_review", "evidence": ["header"]})
            return {"items": items}

        models.CLIENT_OVERRIDE["client"] = FakeClient(responder=responder)
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        self.assertEqual(replies, [[], ["rejected"]])
        self.assertEqual(result["retries"].get("human_packet"), 1)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])

    def test_classification_retries_twice_then_reports_failure(self):
        calls = {"triage": 0}
        error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))

        class Flaky(FakeClient):
            pass

        client = Flaky()

        def create(**kwargs):
            if "work_units/agent_review.md" not in kwargs["system"][-1]["text"]:
                calls["triage"] += 1
                raise error
            return FakeMessages(client).create(**kwargs)

        client.messages = SimpleNamespace(create=create)
        client.beta = SimpleNamespace(messages=client.messages)
        models.CLIENT_OVERRIDE["client"] = client
        result = run_pipeline(self.request(simple_book(self.dir / "b.xlsx", tab="SynthXYZ")))
        self.assertEqual(calls["triage"], 3)
        self.assertEqual(result["retries"].get("structure"), 2)
        self.assertIn("model_failed", result["issue_summary"]["by_kind"])

    def test_every_bundle_failing_keeps_rule_classification_and_does_not_fail_the_run(self):
        # Three bundles each retried twice must still read as "2 of 2" (D88 limit is per bundle),
        # so the operator guide accepts it and the run ends needs_review, not failed.
        write_xlsx(self.dir / "multi.xlsx", [
            {"name": "길드원 명단", "cells": [{"r": "A1", "t": "str", "v": "이름"}, {"r": "A2", "t": "str", "v": "SYNTH"}]},
            {"name": "은행 입출금", "cells": [{"r": "A1", "t": "str", "v": "입금"}, {"r": "A2", "v": "10"}, {"r": "A3", "v": "5"}, {"r": "A4", "f": "SUM(A2:A3)", "v": "15"}]},
            {"name": "메모", "cells": [{"r": "A1", "t": "str", "v": "공지"}]},
        ])
        error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))
        client = FakeClient()

        def create(**kwargs):
            raise error

        client.messages = SimpleNamespace(create=create)
        client.beta = SimpleNamespace(messages=client.messages)
        models.CLIENT_OVERRIDE["client"] = client
        result = run_pipeline(self.request(self.dir / "multi.xlsx"))
        self.assertNotEqual(result["status"], "failed", result.get("fail_code"))
        self.assertEqual(result["retries"].get("structure"), 2)
        self.assertGreaterEqual(result["issue_summary"]["by_kind"].get("model_failed", 0), 3)

    def failing_client(self) -> FakeClient:
        error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))
        client = FakeClient()

        def create(**kwargs):
            raise error

        client.messages = SimpleNamespace(create=create)
        client.beta = SimpleNamespace(messages=client.messages)
        return client

    def test_a_missing_api_key_is_a_model_failure_for_a_person_not_a_crash(self):
        error = TypeError('"Could not resolve authentication method. Expected one of api_key, auth_token, or credentials to be set."')
        client = FakeClient()

        def create(**kwargs):
            raise error

        client.messages = SimpleNamespace(create=create)
        client.beta = SimpleNamespace(messages=client.messages)
        models.CLIENT_OVERRIDE["client"] = client
        result = run_pipeline(self.request(money_book(self.dir / "b.xlsx")))
        self.assertEqual(result["status"], "needs_review", result.get("fail_code"))
        self.assertIn("classification_failed", result["issue_summary"]["by_kind"])
        self.assertIn("model_failed", result["issue_summary"]["by_kind"])
        other = TypeError("some other bug")
        client.messages = SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(other))
        client.beta = SimpleNamespace(messages=client.messages)
        with self.assertRaises(Exception):  # a TypeError that is not about credentials still surfaces
            run_pipeline(self.request(money_book(self.dir / "c.xlsx"), guild="synth-guild-b"))

    def test_all_model_calls_failing_goes_to_a_person_even_if_rules_classify_everything(self):
        models.CLIENT_OVERRIDE["client"] = self.failing_client()
        result = run_pipeline(self.request(money_book(self.dir / "b.xlsx")))
        self.assertEqual(result["status"], "needs_review", result["issue_summary"])
        kinds = result["issue_summary"]["by_kind"]
        self.assertIn("classification_failed", kinds)
        self.assertEqual(result["issue_summary"]["block"], 1 + kinds.get("unresolved_item", 0) + kinds.get("review_missing", 0))
        row = [r for r in result["issues"] if r["kind"] == "classification_failed"][0]
        self.assertEqual((row["severity"], row["retry"], row["node"]), ("block", False, "structure"))

    def test_rerun_after_total_failure_goes_on_and_a_second_failure_goes_back_to_review(self):
        book = simple_book(self.dir / "b.xlsx", tab="SynthXYZ")
        models.CLIENT_OVERRIDE["client"] = self.failing_client()
        first = run_pipeline(self.request(book))
        self.assertEqual(first["status"], "needs_review")
        good = FakeClient()
        models.CLIENT_OVERRIDE["client"] = good
        second = run_pipeline(self.request(book, fresh_classify=True))
        self.assertEqual(second["status"], "confirmed", second["issue_summary"])
        self.assertNotIn("classification_failed", second["issue_summary"]["by_kind"])
        self.assertIn("triage", good.kinds)
        again = FakeClient()
        models.CLIENT_OVERRIDE["client"] = self.failing_client()
        third = run_pipeline(self.request(book, guild="synth-guild-b", fresh_classify=True))
        self.assertEqual(third["status"], "needs_review")
        self.assertIn("classification_failed", third["issue_summary"]["by_kind"])
        del again

    def test_fresh_classify_reads_no_cached_answer(self):
        book = simple_book(self.dir / "b.xlsx", tab="SynthXYZ")
        client = FakeClient()
        models.CLIENT_OVERRIDE["client"] = client
        run_pipeline(self.request(book, model="api"))
        self.assertEqual(client.kinds.count("triage"), 1)
        run_pipeline(self.request(book, guild="synth-guild-b"))  # same sheet, shared cache: answer reused
        self.assertEqual(client.kinds.count("triage"), 1)
        run_pipeline(self.request(book, guild="synth-guild-c", fresh_classify=True))
        self.assertEqual(client.kinds.count("triage"), 2)

    def sale_log_book(self, path: Path) -> Path:
        """Three tabs made from one template (a tab per date) with no formulas."""
        tabs = []
        for day in (1, 2, 3):
            rows = [{"r": "A1", "t": "str", "v": "아이템명"}, {"r": "B1", "t": "str", "v": "획득자"}, {"r": "C1", "t": "str", "v": "구매자"}, {"r": "D1", "t": "str", "v": "비용"}]
            for i in range(2, 4):
                rows += [{"r": f"A{i}", "t": "str", "v": f"합성아이템{i}"}, {"r": f"B{i}", "t": "str", "v": "합성갑"}, {"r": f"C{i}", "t": "str", "v": "합성을"}, {"r": f"D{i}", "v": str(i * 10)}]
            tabs.append({"name": f"Synth판매일{day}", "cells": rows})
        write_xlsx(path, tabs)
        return path

    def sibling_responder(self, odd_one_out: bool):
        def responder(prompt, kind):
            if kind != "triage":
                return {"items": []}
            _head, _sep, tail = prompt.partition(PROMPT_SEPARATOR)
            items = []
            for item in json.loads(tail):
                label = item.get("tab") or ""
                slot = "guild.participation" if odd_one_out and label.endswith("3") else "guild.source"
                items.append({"id": item["id"], "decision": "keep", "slot": slot, "feature": None, "part": None, "reason": "model"})
            return {"items": items}

        return responder

    def test_same_shaped_tabs_in_different_places_go_to_a_person(self):
        book = self.sale_log_book(self.dir / "s.xlsx")
        models.CLIENT_OVERRIDE["client"] = FakeClient(responder=self.sibling_responder(odd_one_out=True))
        flipped = run_pipeline(self.request(book))
        self.assertEqual(flipped["status"], "needs_review", flipped["issue_summary"])
        rows = [r for r in flipped["issues"] if r["kind"] == "sibling_slot_mismatch"]
        self.assertEqual([(r["severity"], r["count"], r["tab_index"]) for r in rows], [("block", 3, 1)])
        models.CLIENT_OVERRIDE["client"] = FakeClient(responder=self.sibling_responder(odd_one_out=False))
        same = run_pipeline(self.request(book, guild="synth-guild-b", fresh_classify=True))  # no cached flipped answer
        self.assertEqual(same["status"], "confirmed", same["issue_summary"])
        self.assertNotIn("sibling_slot_mismatch", same["issue_summary"]["by_kind"])

    def test_bundles_run_in_parallel_groups_and_map_features(self):
        write_xlsx(self.dir / "multi.xlsx", [
            {"name": "길드원 명단", "cells": [{"r": "A1", "t": "str", "v": "이름"}, {"r": "A2", "t": "str", "v": "SYNTH"}]},
            {"name": "은행 입출금", "cells": [{"r": "A1", "t": "str", "v": "입금"}, {"r": "A2", "v": "10"}, {"r": "A3", "v": "5"}, {"r": "A4", "f": "SUM(A2:A3)", "v": "15"}]},
            {"name": "메모", "cells": [{"r": "A1", "t": "str", "v": "공지"}]},
        ])
        client = FakeClient()
        models.CLIENT_OVERRIDE["client"] = client
        result = run_pipeline(self.request(self.dir / "multi.xlsx"))
        self.assertEqual(client.kinds.count("triage"), 3)  # one call per bundle
        self.assertEqual(result["bundle_first"].get("members"), 1)
        self.assertEqual(result["bundle_first"].get("bank"), 1)
        self.assertEqual(result["bundle_first"].get("other"), 1)
        doc = json.loads((self.dir / "work" / GUILD / "runs" / result["run_id"] / "bundles.json").read_text(encoding="utf-8"))
        self.assertEqual([row["tab_index"] for row in doc["tabs"]], [1, 2, 3])
        self.assertEqual({row["first"] for row in doc["tabs"]}, {"members", "bank", "other"})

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
