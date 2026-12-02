import { randomBytes } from "node:crypto";
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { recordModelCall } from "../usage.js";
import {
  SCREENSHOT_MODEL,
  UploadRejected,
  assertUpload,
  screenshotBackend,
} from "./limits.js";
import { readViaJobServer } from "./job-server.js";
import { buildPrompt, loadGameProfile, schemaJson } from "./profile.js";
import { fakeReadResult, validateOutput } from "./validate.js";

function extensionFor(mediaType) {
  if (mediaType === "image/jpeg") return ".jpg";
  if (mediaType === "image/webp") return ".webp";
  return ".png";
}

function parseJson(text) {
  if (text == null) return null;
  if (typeof text === "object") return text;
  const raw = String(text).trim();
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    const start = raw.indexOf("{");
    const end = raw.lastIndexOf("}");
    if (start >= 0 && end > start) {
      try {
        return JSON.parse(raw.slice(start, end + 1));
      } catch {
        return null;
      }
    }
    return null;
  }
}

export function parseCliStdout(stdout) {
  const parsed = parseJson(stdout);
  if (!parsed) return { output: { kind: "unknown", rows: [] }, claudeJson: {} };
  if (parsed.structured_output && typeof parsed.structured_output === "object") {
    return { output: parsed.structured_output, claudeJson: parsed };
  }
  if (typeof parsed.result === "string") {
    const inner = parseJson(parsed.result);
    return { output: inner && typeof inner === "object" ? inner : { kind: "unknown", rows: [] }, claudeJson: parsed };
  }
  if (parsed.result && typeof parsed.result === "object") {
    return { output: parsed.result, claudeJson: parsed };
  }
  if (parsed.kind || parsed.rows) {
    return { output: parsed, claudeJson: parsed };
  }
  return { output: { kind: "unknown", rows: [] }, claudeJson: parsed };
}

function isLoginRequired({ stdout, stderr, claudeJson }) {
  const blob = `${stderr || ""}\n${stdout || ""}\n${claudeJson?.result || ""}\n${claudeJson?.error || ""}`;
  if (/not logged in|claude auth login|please run.*login|authentication_error/i.test(blob)) return true;
  if (claudeJson?.is_error && /login|auth|unauthorized/i.test(blob)) return true;
  return false;
}

export function claudeArgv({ tmpPath, prompt, schema, model = SCREENSHOT_MODEL }) {
  return [
    "-p",
    "--model",
    model,
    "--output-format",
    "json",
    "--json-schema",
    schema,
    "--allowedTools",
    // Claude Code permission rules: "//" prefixes an absolute path ("/x" would be project-relative).
    `Read(/${tmpPath})`,
    "--disallowedTools",
    "Bash,Write,Edit,WebFetch,WebSearch",
    "--",
    prompt,
  ];
}

function spawnClaude({ tmpPath, prompt, schema }) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      "claude",
      claudeArgv({ tmpPath, prompt, schema }),
      { stdio: ["ignore", "pipe", "pipe"] },
    );
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => {
      stdout += chunk;
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk;
    });
    child.on("error", reject);
    child.on("close", (code) => {
      resolve({ stdout, stderr, code });
    });
  });
}

async function defaultApiRunner({ bytes, mediaType, prompt }) {
  const Anthropic = (await import("@anthropic-ai/sdk")).default;
  const { zodOutputFormat } = await import("@anthropic-ai/sdk/helpers/zod");
  const { ScreenshotRead } = await import("./schema.js");
  const client = new Anthropic();
  // Stable structured outputs: messages.parse + output_config.format (output_format is deprecated).
  return client.messages.parse({
    model: SCREENSHOT_MODEL,
    max_tokens: 4096,
    messages: [
      {
        role: "user",
        content: [
          {
            type: "image",
            source: {
              type: "base64",
              media_type: mediaType,
              data: bytes.toString("base64"),
            },
          },
          { type: "text", text: prompt },
        ],
      },
    ],
    output_config: { format: zodOutputFormat(ScreenshotRead) },
  });
}

function emptyResult(profile, extra = {}) {
  return {
    kind: "unknown",
    game: profile?.game || "",
    boss_guess: null,
    rows: [],
    ...extra,
  };
}

async function writeTemp(bytes, mediaType) {
  const dir = await mkdtemp(join(tmpdir(), "guildops-ss-"));
  const path = join(dir, `${randomBytes(8).toString("hex")}${extensionFor(mediaType)}`);
  await writeFile(path, bytes);
  return { dir, path };
}

async function removeTemp(tmp) {
  if (!tmp) return;
  try {
    if (tmp.path && existsSync(tmp.path)) await rm(tmp.path, { force: true });
  } catch {
    /* still try the directory */
  }
  try {
    if (tmp.dir && existsSync(tmp.dir)) await rm(tmp.dir, { recursive: true, force: true });
  } catch {
    /* ignore */
  }
}

// Backend job_server: the job server calls the model and writes the usage row (065); this face only checks the image
// before sending it and the answer after (validateOutput), so it records no second row.
async function readThroughJobServer({ bytes, game, profile, names, kindHint, guildId, userId, jobServer }) {
  const sniffed = assertUpload({ bytes, count: 1 });
  const res = await readViaJobServer({
    bytes,
    mediaType: sniffed.mediaType,
    game: profile.game || game,
    rosterNames: names,
    kindHint,
    guildId,
    userId,
    ...(jobServer || {}),
  });
  if (res.readDisabled) {
    return { ...emptyResult(profile), usage: null, loginRequired: false, readDisabled: true, errorKind: "read_disabled" };
  }
  const output = res.ok && res.output ? validateOutput(res.output, { profile, rosterNames: names }) : emptyResult(profile);
  const usage = res.usage
    ? {
        feature: "screenshot_read",
        backend: res.usage.backend || "anthropic_api",
        model: res.usage.model || SCREENSHOT_MODEL,
        guildId,
        userId,
        inputTokens: Number(res.usage.input_tokens) || 0,
        outputTokens: Number(res.usage.output_tokens) || 0,
        cacheReadTokens: Number(res.usage.cache_read_tokens) || 0,
        cacheWriteTokens: Number(res.usage.cache_write_tokens) || 0,
        costUsd: res.usage.cost_usd ?? null,
        latencyMs: res.usage.latency_ms ?? null,
        ok: Boolean(res.usage.ok),
        errorKind: res.usage.error_kind || null,
        loggedBy: "job_server",
      }
    : null;
  return { ...output, usage, loginRequired: false, errorKind: res.errorKind || null };
}

export async function readScreenshot({
  bytes,
  mediaType: mediaTypeHint,
  game,
  rosterNames,
  kindHint,
  store,
  guildId,
  userId,
  runner,
  backend,
  jobServer,
} = {}) {
  const started = Date.now();
  const chosen = backend || screenshotBackend();
  let mediaType = mediaTypeHint;
  const names = Array.isArray(rosterNames) ? rosterNames.map((name) => String(name)) : [];
  const profile = loadGameProfile(game);
  if (chosen === "off") {
    // Reading is switched off for this deployment: no model call, no usage row, image untouched.
    const sniffedOff = assertUpload({ bytes, count: 1 });
    mediaType = sniffedOff.mediaType;
    return { ...emptyResult(profile), usage: null, loginRequired: false, readDisabled: true, errorKind: "read_disabled" };
  }
  if (chosen === "job_server") {
    return readThroughJobServer({ bytes, game, profile, names, kindHint, guildId, userId, jobServer });
  }
  const prompt = buildPrompt({ profile, rosterNames: names, tmpPath: null, kindHint });
  let tmp = null;
  let usageOk = false;
  let errorKind = null;
  let claudeJson = {};
  let apiUsage = null;
  let output = emptyResult(profile);
  let loginRequired = false;

  try {
    const sniffed = assertUpload({ bytes, count: 1 });
    mediaType = sniffed.mediaType;

    if (chosen === "fake") {
      output = validateOutput(fakeReadResult({ kindHint, rosterNames: names, game: profile.game }), {
        profile,
        rosterNames: names,
      });
      usageOk = true;
    } else if (chosen === "anthropic_api") {
      const run = runner || defaultApiRunner;
      const res = await run({
        bytes,
        mediaType,
        prompt: buildPrompt({ profile, rosterNames: names, kindHint }),
        model: SCREENSHOT_MODEL,
      });
      apiUsage = res?.usage || null;
      if (res?.stop_reason === "refusal" || !res?.parsed_output) {
        output = emptyResult(profile);
        usageOk = Boolean(res?.parsed_output);
        errorKind = res?.stop_reason === "refusal" ? "refusal" : "parse_failed";
      } else {
        output = validateOutput(res.parsed_output, { profile, rosterNames: names });
        usageOk = true;
      }
    } else {
      tmp = await writeTemp(bytes, mediaType);
      const cliPrompt = buildPrompt({
        profile,
        rosterNames: names,
        tmpPath: tmp.path,
        kindHint,
      });
      const run = runner || spawnClaude;
      const res = await run({
        tmpPath: tmp.path,
        prompt: cliPrompt,
        schema: schemaJson(),
        model: SCREENSHOT_MODEL,
      });
      const parsed = parseCliStdout(res?.stdout);
      claudeJson = parsed.claudeJson || {};
      loginRequired = isLoginRequired({
        stdout: res?.stdout,
        stderr: res?.stderr,
        claudeJson,
      });
      if (loginRequired) {
        output = emptyResult(profile);
        errorKind = "login_required";
        usageOk = false;
      } else {
        output = validateOutput(parsed.output, { profile, rosterNames: names });
        usageOk = !claudeJson.is_error;
        if (claudeJson.is_error) errorKind = "claude_error";
        // The CLI blocked a tool (e.g. the image Read): the read did not happen.
        if (usageOk && Array.isArray(parsed.claudeJson?.permission_denials) && parsed.claudeJson.permission_denials.length) {
          usageOk = false;
          errorKind = "cli_permission_denied";
        }
        // A run with no parseable JSON (bad flags, CLI error text) is a failure, not an empty read.
        if (usageOk && !parsed.claudeJson?.usage && !res?.stdout?.trim()?.startsWith("{")) {
          usageOk = false;
          errorKind = "cli_output_unparsed";
        }
      }
    }
  } catch (err) {
    if (err instanceof UploadRejected) throw err;
    errorKind = err?.code || err?.message || "read_failed";
    if (isLoginRequired({ stdout: "", stderr: String(err?.message || ""), claudeJson: {} })) {
      loginRequired = true;
      errorKind = "login_required";
    }
    output = emptyResult(profile);
    usageOk = false;
  } finally {
    await removeTemp(tmp);
  }

  const usage = await recordModelCall(store, {
    feature: "screenshot_read",
    backend: chosen === "fake" ? "claude_cli" : chosen,
    model: SCREENSHOT_MODEL,
    guildId,
    userId,
    claudeJson,
    usage: apiUsage,
    latencyMs: Date.now() - started,
    ok: usageOk,
    errorKind,
  });

  return {
    ...output,
    usage,
    loginRequired,
    errorKind,
  };
}

export async function readScreenshots({ files, game, rosterNames, kindHint, store, guildId, userId, runner, backend, jobServer }) {
  const list = Array.isArray(files) ? files : [];
  if (!list.length) {
    throw new UploadRejected("image_empty", "사진을 올려 주세요");
  }
  if (list.length > 3) {
    throw new UploadRejected("too_many_images", "사진은 한 번에 세 장까지예요");
  }
  const merged = { kind: "unknown", game, boss_guess: null, rows: [], usage: [], loginRequired: false, errorKind: null };
  const chosen = backend || screenshotBackend();
  const readOne = (file) =>
    readScreenshot({
      bytes: file.bytes,
      mediaType: file.mediaType,
      game,
      rosterNames,
      kindHint,
      store,
      guildId,
      userId,
      runner,
      backend: chosen,
      jobServer,
    });
  // The job server reads the photos of one upload side by side (the route has 60 s); a local claude -p runs one at a time.
  const results = chosen === "job_server" ? await Promise.all(list.map(readOne)) : [];
  for (const [index, file] of list.entries()) {
    const result = chosen === "job_server" ? results[index] : await readOne(file);
    if (result.kind && result.kind !== "unknown") merged.kind = result.kind;
    if (result.boss_guess) merged.boss_guess = result.boss_guess;
    merged.game = result.game || merged.game;
    merged.rows.push(...result.rows);
    if (result.usage) merged.usage.push(result.usage);
    if (result.loginRequired) merged.loginRequired = true;
    if (result.readDisabled) merged.readDisabled = true;
    if (result.errorKind) merged.errorKind = result.errorKind;
  }
  return merged;
}
