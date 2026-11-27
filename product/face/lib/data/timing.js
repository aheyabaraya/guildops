import { AsyncLocalStorage } from "node:async_hooks";

const faceTiming = new AsyncLocalStorage();

export function enterFaceTiming() {
  const store = { dbMs: 0, statements: 0 };
  faceTiming.enterWith(store);
  return store;
}

export function markFaceTiming({ dbMs, statements } = {}) {
  const store = faceTiming.getStore();
  if (!store) return;
  if (dbMs != null) store.dbMs = dbMs;
  if (statements != null) store.statements = statements;
  // One structured line per page read; visible in Vercel runtime logs. No user or guild data.
  if (process.env.GUILDOPS_TIMING_LOG !== "0") {
    console.info(`[face_read] db_ms=${Math.round(Number(store.dbMs) || 0)} statements=${Number(store.statements) || 0}`);
  }
}

export function bumpSqlStatements(n = 1) {
  const store = faceTiming.getStore();
  if (!store) return;
  store.statements += n;
}

export function takeFaceTiming() {
  return faceTiming.getStore() || null;
}

export function formatServerTiming({ dbMs = 0, statements = 0 } = {}) {
  const dur = Math.max(0, Math.round(Number(dbMs) || 0));
  const rt = String(Number(statements) || 0);
  return `db;dur=${dur};desc="face_read", rt;desc="${rt}"`;
}
