const CONTENT_FIELDS = new Set(["prompt", "image", "result", "text"]);
const FEATURES = new Set(["screenshot_read", "dashboard_ask", "mapping", "operator_chat", "other"]);
const BACKENDS = new Set(["claude_cli", "anthropic_api", "grok_cli"]);

function toInt(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n < 0) return 0;
  return Math.trunc(n);
}

function firstDefined(...values) {
  for (const value of values) {
    if (value !== undefined && value !== null) return value;
  }
  return null;
}

function modelFromUsageMap(modelUsage) {
  if (!modelUsage || typeof modelUsage !== "object") return "";
  const first = Object.keys(modelUsage)[0];
  return first ? String(first) : "";
}

export function mapModelUsage(fields = {}) {
  const claude = fields.claudeJson && typeof fields.claudeJson === "object" ? fields.claudeJson : {};
  const usage = fields.usage && typeof fields.usage === "object" ? fields.usage : claude.usage || {};
  const isError = Boolean(claude.is_error) || Boolean(fields.is_error);
  const ok = fields.ok !== undefined ? Boolean(fields.ok) : !isError;
  return {
    feature: fields.feature,
    backend: fields.backend,
    model: fields.model || modelFromUsageMap(claude.modelUsage) || "",
    guildId: firstDefined(fields.guildId, fields.guild_id),
    userId: firstDefined(fields.userId, fields.user_id),
    inputTokens: toInt(usage.input_tokens),
    outputTokens: toInt(usage.output_tokens),
    cacheReadTokens: toInt(usage.cache_read_input_tokens),
    cacheWriteTokens: toInt(usage.cache_creation_input_tokens),
    costUsd: firstDefined(fields.costUsd, fields.cost_usd, claude.total_cost_usd),
    latencyMs: firstDefined(fields.latencyMs, fields.latency_ms, claude.duration_ms),
    ok,
    errorKind: firstDefined(fields.errorKind, fields.error_kind, isError ? "claude_error" : null),
  };
}

export async function recordModelCall(store, fields = {}) {
  const blocked = Object.keys(fields).filter((key) => CONTENT_FIELDS.has(key));
  if (blocked.length) {
    throw new Error("content_field_refused");
  }
  const row = mapModelUsage(fields);
  if (!FEATURES.has(row.feature)) {
    throw new Error("feature_not_allowed");
  }
  if (!BACKENDS.has(row.backend)) {
    throw new Error("backend_not_allowed");
  }
  if (!row.model) {
    throw new Error("model_missing");
  }
  if (store?.insertUsageLog) {
    await store.insertUsageLog(row);
  }
  return row;
}
