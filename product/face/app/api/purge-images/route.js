import { timingSafeEqual } from "node:crypto";

import { getStore } from "../../../lib/data";

// Deletes expired temporary images (D70). Only a request with the exact bearer secret from the
// environment does anything. The secret is read here and never stored in the repository.
export const dynamic = "force-dynamic";

function sameSecret(given, expected) {
  const a = Buffer.from(String(given || ""));
  const b = Buffer.from(String(expected || ""));
  return a.length === b.length && a.length > 0 && timingSafeEqual(a, b);
}

async function handle(request) {
  const expected = process.env.CRON_SECRET || "";
  if (!expected) return Response.json({ ok: false, error: "purge_off" }, { status: 503 });
  const header = request.headers.get("authorization") || "";
  const given = header.startsWith("Bearer ") ? header.slice(7) : "";
  if (!sameSecret(given, expected)) return Response.json({ ok: false, error: "unauthorized" }, { status: 401 });
  const store = getStore();
  if (typeof store.purgeExpiredTempImages !== "function") return Response.json({ ok: false, error: "not_supported" }, { status: 501 });
  const removed = await store.purgeExpiredTempImages();
  return Response.json({ ok: true, removed });
}

export async function GET(request) {
  return handle(request);
}

export async function POST(request) {
  return handle(request);
}
