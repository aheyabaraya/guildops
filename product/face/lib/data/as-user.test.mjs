// asUser's setup (speed, 2026-12-01): role first, then app.user_id written without a parameter for a uuid, both started
// before the body's first statement so postgres.js sends them together. No database: a recording client.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { createPostgresStore, setSqlForTest } from "./postgres.js";

afterEach(() => setSqlForTest(null));

const USER = "cccccccc-0001-4000-8000-000000000001";

function client({ failSetup = false } = {}) {
  const log = [];
  let open = 0; // setup statements started and not yet answered
  const answer = (rows, fail) =>
    new Promise((resolve, reject) => setTimeout(() => (open -= 1, fail ? reject(new Error("role_missing")) : resolve(rows)), 5));
  const tx = (strings, ...values) => {
    const text = strings.join("?");
    log.push({ text, values, setupOpen: open });
    if (text.includes("set local role")) {
      open += 1;
      return answer([], failSetup);
    }
    return answer([{ role: "operator", character_id: null }]);
  };
  tx.unsafe = (text) => {
    log.push({ text, values: [], setupOpen: open, unsafe: true });
    open += 1;
    return answer([]);
  };
  return { log, sql: { begin: async (fn) => fn(tx) } };
}

test("role, then the user id as a literal, both started before the body's statement", async () => {
  const c = client();
  setSqlForTest(c.sql);
  const out = await createPostgresStore().membership(USER, "g-synth");
  assert.equal(out.role, "operator");
  assert.equal(c.log[0].text, "set local role guildops_app");
  assert.equal(c.log[1].text, `select set_config('app.user_id', '${USER}', true)`);
  assert.equal(c.log[1].unsafe, true);
  assert.match(c.log[2].text, /from guildops_v07\.memberships/);
  assert.equal(c.log[2].setupOpen, 2, "the body's statement goes out while both setup statements are in flight");
});

test("a user id that is not a uuid goes as a parameter, never into the text", async () => {
  const c = client();
  setSqlForTest(c.sql);
  await createPostgresStore().getGuild("g-synth", "x'); drop table t; --").catch(() => {});
  assert.equal(c.log[1].unsafe, undefined);
  assert.deepEqual(c.log[1].values, ["x'); drop table t; --"]);
  assert.ok(!c.log.some((row) => row.unsafe && row.text.includes("drop")));
});

test("a failed setup is the error the caller sees", async () => {
  const c = client({ failSetup: true });
  setSqlForTest(c.sql);
  await assert.rejects(createPostgresStore().membership(USER, "g-synth"), (err) => err.message === "v07_query_failed" && /role_missing/.test(err.cause?.message));
});
