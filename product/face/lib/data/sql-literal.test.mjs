// The literals of the one-round-trip upload batches (speed, 2026-12-01): only strict character sets reach the SQL text.
import assert from "node:assert/strict";
import { test } from "node:test";

import { isGuildRef, lit } from "./sql-literal.js";

const bad = (fn) => assert.throws(fn, (err) => err.code === "bad_literal");

test("good values become quoted literals with nothing else in them", () => {
  assert.equal(lit.uuid("AAAAAAAA-0001-4000-8000-000000000001"), "'aaaaaaaa-0001-4000-8000-000000000001'::uuid");
  assert.equal(lit.userText(""), "''");
  assert.equal(lit.userText("cccccccc-0001-4000-8000-000000000001"), "'cccccccc-0001-4000-8000-000000000001'");
  assert.equal(lit.guildRef("g-zeus"), "'g-zeus'");
  assert.equal(lit.runner("modal"), "'modal'");
  assert.equal(lit.int(3), "3");
  assert.equal(lit.base64(Buffer.from("PK\x03\x04합성").toString("base64")), `'${Buffer.from("PK\x03\x04합성").toString("base64")}'`);
  assert.equal(lit.bytes(Buffer.from([0, 255, 39])), "decode('00ff27', 'hex')");
  assert.equal(lit.sha256("0".repeat(64)), `'${"0".repeat(64)}'`);
});

test("a quote, a backslash, a semicolon or anything outside the set is refused, never escaped", () => {
  for (const value of ["g'; drop table x; --", "g-zeus'", "g\\zeus", "g zeus", "길드", "", "-g", "a".repeat(81), "g-zeus\n"]) {
    bad(() => lit.guildRef(value));
    assert.equal(isGuildRef(value), false, value);
  }
  bad(() => lit.uuid("aaaaaaaa-0001-4000-8000-00000000000'"));
  bad(() => lit.uuid("not-a-uuid"));
  bad(() => lit.userText("x' or '1'='1"));
  bad(() => lit.runner("Modal"));
  bad(() => lit.runner("a;b"));
  bad(() => lit.sha256("G".repeat(64)));
  bad(() => lit.base64("abc'"));
  bad(() => lit.base64("ab c"));
  bad(() => lit.int(1.5));
  bad(() => lit.int("3"));
  bad(() => lit.int(Number.MAX_SAFE_INTEGER + 2));
});
