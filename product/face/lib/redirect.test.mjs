// POST 뒤 리다이렉트는 요청과 같은 출처의 경로여야 한다.
// request.url이 localhost로 보여도(로컬 next start) Location이 localhost로 튀면 안 된다.
import test from "node:test";
import assert from "node:assert/strict";
import { redirectFace } from "./http.js";

test("redirectFace answers with a same-origin path, never an absolute localhost URL", () => {
  const request = new Request("http://localhost:3456/g/g-zeus/bids", { method: "POST" });
  const res = redirectFace(request, "g-zeus", { role: "member", area: "bid", notice: "ok" });
  assert.equal(res.status, 303);
  const location = res.headers.get("location");
  assert.ok(location.startsWith("/g/g-zeus?"), location);
  assert.ok(!location.includes("://"), location);
  assert.ok(!location.includes("localhost"), location);
  assert.equal(new URL(location, "http://127.0.0.1:3456/g/g-zeus/bids").host, "127.0.0.1:3456");
});

test("redirectFace drops empty params and keeps the role/area/notice query", () => {
  const request = new Request("http://127.0.0.1:3456/g/g-zeus/withdrawals", { method: "POST" });
  const res = redirectFace(request, "g-zeus", { role: "operator", area: "tasks", notice: "", period: "7d" });
  const url = new URL(res.headers.get("location"), "http://127.0.0.1:3456");
  assert.equal(url.pathname, "/g/g-zeus");
  assert.equal(url.searchParams.get("role"), "operator");
  assert.equal(url.searchParams.get("notice"), null);
  assert.equal(url.searchParams.get("period"), "7d");
});
