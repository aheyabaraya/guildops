"""usage_log maps claude JSON and refuses content fields. No network."""

from __future__ import annotations

import unittest

from product.service.usage_log import record_model_call


CLAUDE_JSON = {
    "type": "result",
    "is_error": False,
    "duration_ms": 321,
    "total_cost_usd": 0.001234,
    "usage": {
        "input_tokens": 12,
        "output_tokens": 34,
        "cache_read_input_tokens": 5,
        "cache_creation_input_tokens": 7,
    },
    "modelUsage": {
        "claude-haiku-5-5": {
            "inputTokens": 12,
            "outputTokens": 34,
        }
    },
    "result": "synthetic-ignored-text",
}


class UsageLogTest(unittest.TestCase):
    def test_maps_claude_json_usage_fields(self):
        captured = []
        row = record_model_call(
            captured.append,
            feature="screenshot_read",
            backend="claude_cli",
            claude_json=CLAUDE_JSON,
        )
        self.assertEqual(len(captured), 1)
        self.assertEqual(row["input_tokens"], 12)
        self.assertEqual(row["output_tokens"], 34)
        self.assertEqual(row["cache_read_tokens"], 5)
        self.assertEqual(row["cache_write_tokens"], 7)
        self.assertEqual(row["cost_usd"], 0.001234)
        self.assertEqual(row["latency_ms"], 321)
        self.assertEqual(row["model"], "claude-haiku-5-5")
        self.assertTrue(row["ok"])
        self.assertIsNone(row["error_kind"])
        self.assertNotIn("result", row)
        self.assertNotIn("prompt", row)
        self.assertNotIn("image", row)

    def test_prompt_and_image_kwargs_are_refused(self):
        with self.assertRaises(ValueError) as prompt_err:
            record_model_call(
                lambda _row: None,
                feature="other",
                backend="claude_cli",
                model="synthetic-model",
                prompt="nope",
            )
        self.assertEqual(str(prompt_err.exception), "content_field_refused")
        with self.assertRaises(ValueError) as image_err:
            record_model_call(
                lambda _row: None,
                feature="other",
                backend="claude_cli",
                model="synthetic-model",
                image="nope",
            )
        self.assertEqual(str(image_err.exception), "content_field_refused")
        with self.assertRaises(ValueError):
            record_model_call(
                lambda _row: None,
                feature="other",
                backend="claude_cli",
                model="synthetic-model",
                result="nope",
            )
        with self.assertRaises(ValueError):
            record_model_call(
                lambda _row: None,
                feature="other",
                backend="claude_cli",
                model="synthetic-model",
                text="nope",
            )


if __name__ == "__main__":
    unittest.main()
