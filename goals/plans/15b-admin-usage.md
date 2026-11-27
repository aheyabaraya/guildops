# Plan 15b — Admin usage screen

**Status: done.** Implementer: Grok 4.6. Decisions: D63, D64. Depends on 15a (sessions, data layer in `product/face/lib/data/`).

## Goal

A service admin (`guildops_v07.users.is_admin = true`, not a guild role) opens `/admin/usage` and sees model-call usage from `guildops_v07.model_usage_logs`: totals and a list, grouped by day, feature, backend, model, guild, with the 1일 / 7일 / 1달 period switch. Mobile responsive (375px, no horizontal scroll; tables fold into card rows under 760px).

## Build

- Store methods (both backends): `usageTotals({period, groupBy})`, `usageRows({period, limit})`, `isAdmin(userId)`. Fixture backend ships ~20 synthetic log rows.
- Page `product/face/app/admin/usage/page.js`: chips (calls, input tokens, output tokens, cost USD, error rate), group-by tabs (일 / 기능 / 모델 / 백엔드 / 길드), list of recent calls (time, feature, backend, model, tokens, cost, latency, ok). No prompt/image/result text exists or is shown.
- Access: session required and `isAdmin`; otherwise 404 (do not reveal the page). Guild roles never grant it.
- JS logger `product/face/lib/usage.js`: `recordModelCall(store, {feature, backend, model, guildId, userId, usage, costUsd, latencyMs, ok, errorKind})`; throws if any key named `prompt`, `image`, `result`, `text` is passed. Mirror of `product/service/usage_log.py`. Map `claude -p --output-format json` (`usage.input_tokens`, `usage.output_tokens`, `usage.cache_read_input_tokens`, `usage.cache_creation_input_tokens`, `total_cost_usd`, `duration_ms`, `is_error`) and Anthropic SDK `response.usage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`).
- Dev only (fixture backend, non-production): `?admin=1` selects a synthetic admin.

## Tests that must FAIL the bad cases

1. no session / member / operator / approver → `/admin/usage` is 404 and shows no numbers;
2. admin sees totals that equal the sum of fixture rows for the period (compute in the test from the fixture file, not by re-implementing the page);
3. `recordModelCall` with `prompt` or `image` throws;
4. the page HTML contains no column or label for prompt/image/result;
5. 375px: page CSS has the mobile fold (assert the media query and card-row class exist).

## Docs

FUNCTIONAL_SPEC, REQUIREMENTS (V20 → R row), STATUS, NEXT (→ 16), CHANGELOG, wiki/status.

## Done when

`cd face && node --test lib/ && cd ..`, `python3 -m unittest product.service.test_next_face`, `python3 check/check_pr_docs.py` pass.
