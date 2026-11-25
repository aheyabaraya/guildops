import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const SRC = readFileSync(fileURLToPath(new URL("./postgres.js", import.meta.url)), "utf8");

test("every postgres transaction sets local role guildops_app before app.user_id", () => {
  const roleAt = SRC.indexOf("set local role guildops_app");
  const configAt = SRC.indexOf("set_config('app.user_id'");
  assert.ok(roleAt >= 0);
  assert.ok(configAt > roleAt);
  assert.equal(SRC.includes("sql.begin"), true);
});

test("postgres store exposes admin usage methods", () => {
  assert.match(SRC, /is_admin/);
  assert.match(SRC, /model_usage_logs/);
  assert.match(SRC, /usageTotals/);
  assert.match(SRC, /usageRows/);
  assert.match(SRC, /insertUsageLog/);
});

test("postgres store calls invoker split functions", () => {
  assert.match(SRC, /guildops_v07\.create_split_draft/);
  assert.match(SRC, /guildops_v07\.approve_settlement/);
  assert.match(SRC, /guildops_v07\.post_settlement/);
});

test("session and invite steps call definer functions and skip table grants", () => {
  assert.match(SRC, /guildops_v07\.find_session/);
  assert.match(SRC, /guildops_v07\.revoke_session/);
  assert.match(SRC, /guildops_v07\.revoke_all_sessions/);
  assert.match(SRC, /guildops_v07\.redeem_invite_create_session/);
  assert.match(SRC, /guildops_v07\.insert_invite/);
  assert.equal(SRC.includes("insert_session"), false);
  assert.equal(/guildops_v07\.redeem_invite\(/.test(SRC), false);
  assert.equal(/from\s+guildops_v07\.sessions/.test(SRC), false);
  assert.equal(/insert\s+into\s+guildops_v07\.sessions/.test(SRC), false);
  assert.equal(/from\s+guildops_v07\.invites/.test(SRC), false);
  assert.equal(/insert\s+into\s+guildops_v07\.invites/.test(SRC), false);
});
