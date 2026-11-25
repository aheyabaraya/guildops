import { backendName, hash } from "./session.js";
import { getStore } from "./store.js";
import { getSql, sqlCalls, wrapSql } from "./postgres.js";
import { buildFixtureFaceRead } from "./face-read-fixture.js";
import { validateFaceRead } from "./validate.js";
import { markFaceTiming } from "./timing.js";
import {
  faceReadCacheKey,
  readCachedPayload,
  writeCachedPayload,
} from "../cache.js";

export async function postgresFaceRead({
  sql,
  cookieValue,
  guild,
  area,
  tab,
  period,
} = {}) {
  const client = sql ? wrapSql(sql) : getSql();
  const tokenHash = cookieValue ? hash(cookieValue) : null;
  const rows = await client`select guildops_v07.face_read(${tokenHash}, ${guild}, ${area}, ${tab}, ${period}) as r`;
  const raw = rows?.[0]?.r ?? rows?.[0];
  if (raw && typeof raw === "string") return JSON.parse(raw);
  return raw;
}

async function cachedPostgresRead(args) {
  const userKey = args.cookieValue ? hash(args.cookieValue).toString("hex") : "anon";
  const key = faceReadCacheKey({
    guild: args.guild,
    area: args.area,
    tab: args.tab,
    period: args.period,
    userKey,
  });
  const hit = readCachedPayload(key);
  if (hit) return hit;
  const payload = await postgresFaceRead(args);
  writeCachedPayload(key, payload);
  return payload;
}

export async function faceRead(opts = {}) {
  const started = performance.now();
  const store = opts.store || getStore();
  const backend = opts.backend || (opts.store ? store.name : backendName());
  let payload;
  let signedIn = false;
  let userKey = "anon";
  let statements = 0;

  if (backend === "postgres") {
    const counted = { n: 0 };
    payload = await sqlCalls.run(counted, async () => {
      if (opts.skipCache || opts.sql) {
        return postgresFaceRead({
          sql: opts.sql,
          cookieValue: opts.cookieValue,
          guild: opts.guild,
          area: opts.area,
          tab: opts.tab,
          period: opts.period,
        });
      }
      return cachedPostgresRead({
        cookieValue: opts.cookieValue,
        guild: opts.guild,
        area: opts.area,
        tab: opts.tab,
        period: opts.period,
      });
    });
    statements = counted.n;
    signedIn = Boolean(opts.cookieValue) && payload?.ok;
    userKey = opts.cookieValue ? hash(opts.cookieValue).toString("hex") : "anon";
  } else {
    const built = await buildFixtureFaceRead(store, opts);
    payload = built.payload;
    signedIn = built.signedIn;
    userKey = built.userKey;
    statements = 0;
  }

  await validateFaceRead(payload);
  markFaceTiming({ dbMs: performance.now() - started, statements });
  return { payload, signedIn, userKey, statements };
}
