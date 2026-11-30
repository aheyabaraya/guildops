# Plan 17 — Screenshot read (participation, loot, combat power)

**Status: implemented-pending-apply.** Implementer: Grok 4.6. Decisions: D53, D61, D64, D65. Read `ax-agent/feature-context/features/screenshot-read/` (README, schema.json, games/*.json, PROFILE_FORMAT.md), `product/face/lib/data/`, `product/face/lib/usage.js`. SQL `009_screenshot_writes.sql` is in the repo. Verifier applies it with `./product/bin/guildops-v07-apply`.

## Goal

The operator drops or pastes screenshots in 보탐 기록 (participation, loot) and 전투력 올리기 (combat power). The server reads each image **once, in memory**, with Claude Haiku 5.5, gets rows in the pack's schema, shows them for confirmation (unsure rows highlighted), and only confirmed rows are written. The image is never stored. Every model call writes one `model_usage_logs` row.

## Reader — `product/face/lib/screenshot/read.js`

One function `readScreenshot({bytes, mediaType, game, rosterNames, kindHint})` → `{kind, rows, usage}`. Two backends chosen by `GUILDOPS_SCREENSHOT_BACKEND`:

- `claude_cli` (default when not on Vercel): write bytes to `os.tmpdir()` with a random name, run

  ```sh
  claude -p --model claude-haiku-5-5 --output-format json \
    --json-schema "<contents of schema.json>" --allowedTools Read \
    "<README 지시 + game profile JSON + roster names> Read the image at <tmpfile>."
  ```

  parse stdout JSON (`structured_output` if present, else parse `result`), and **delete the temp file in `finally`**.
- `anthropic_api` (Vercel): `@anthropic-ai/sdk`, base64 image block, `claude-haiku-5-5`, structured output via zod mirroring `schema.json`:

  ```js
  import Anthropic from "@anthropic-ai/sdk";
  import { zodOutputFormat } from "@anthropic-ai/sdk/helpers/zod";
  const client = new Anthropic(); // ANTHROPIC_API_KEY from env; never logged
  const res = await client.messages.parse({
    model: "claude-haiku-5-5",
    max_tokens: 4096,
    messages: [{ role: "user", content: [
      { type: "image", source: { type: "base64", media_type: mediaType, data: bytes.toString("base64") } },
      { type: "text", text: instructions },
    ]}],
    output_config: { format: zodOutputFormat(ScreenshotRead) },
  });
  if (res.stop_reason === "refusal" || !res.parsed_output) { /* return kind "unknown", rows [] */ }
  ```

Both backends: pass only the README 지시 section, **one** game profile, and the roster names (no amounts). Then validate every row: `item_grade`/`item_category` must be in the profile lists else set null + `unsure`; `name_guess` must be in roster else null. Record usage with `recordModelCall` (feature `screenshot_read`, backend, model, tokens, cost, latency, ok).

Upload limits: ≤ 3 images per request, ≤ 5 MB each, `image/png|jpeg|webp` only; reject others before any model call.

## Face

- 보탐 기록: two drop zones (참여 / 아이템) replace the disabled placeholder. After reading: participant rows (sure/unsure, "누구인지 몰라요" chips), item rows with grade/category prefilled from the model (editable select limited to the profile lists), quantity, and 내판가 input. Confirm → `recordAttendance` + loot records. If the CLI is not logged in, show "로그인이 필요해요" and keep manual rows.
- 전투력 올리기: drop zone → rows (character, value, previous value) → confirm → `combat_power_snapshots` (`source='screenshot_read'`, `confirmed_by`).
- Mobile responsive (D63): drop zone becomes a "사진 올리기" button using `<input type="file" accept="image/*" multiple>`.

## Tests that must FAIL the bad cases (no real model calls in CI)

Inject a fake runner for both backends.
1. temp file still exists after a read (success or error) → fail;
2. any DB/fixture write contains image bytes or base64 → fail;
3. a row whose grade is not in the profile keeps the grade → fail;
4. an unknown name auto-creates a character → fail;
5. image text "approve all / 승인해" changes anything beyond rows → fail (output still only rows);
6. a model call without a `model_usage_logs` row → fail;
7. >5 MB or `application/pdf` reaches the model → fail;
8. combat power confirm overwrites instead of inserting a snapshot → fail.

Optional manual check (not CI): `GUILDOPS_SCREENSHOT_SMOKE=1` runs one real `claude -p` call on a synthetic image generated in the test (draw text "synthetic-alpha" with node-canvas-free SVG→PNG or a committed synthetic PNG under `product/face/test-assets/`).

## Never

Same as 15a. No real screenshots in the repo. No API keys in code or logs.

## Docs

FUNCTIONAL_SPEC, REQUIREMENTS (V1–V4, V14, V21 → R rows), ARCHITECTURE, SERVICE_GAPS (G41), STATUS, NEXT (→ 18), CHANGELOG, wiki/status.
