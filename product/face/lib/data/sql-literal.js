// SQL literals for one-round-trip statement batches (speed, 2026-12-01). postgres.js with prepare:false (the pooler)
// sends a statement that has parameters as Parse+Describe, waits, then Bind+Execute: two round trips, and nothing goes
// out behind it. A batch without parameters (simple protocol, one implicit transaction) is one round trip. So the
// few values these batches need are written into the text, and each one must match a strict character set first:
// no quote, no backslash, no semicolon can reach the SQL. A value that does not match throws (code bad_literal); the
// caller then takes the parameterized path or refuses. Never build a literal any other way.
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const REF_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/; // a guild slug (g-zeus) or a uuid
const RUNNER_RE = /^[a-z0-9_-]{1,20}$/;
const SHA256_RE = /^[0-9a-f]{64}$/;
const BASE64_RE = /^[A-Za-z0-9+/]*={0,2}$/;

function bad() {
  const err = new Error("bad_literal");
  err.code = "bad_literal";
  return err;
}

function checked(value, re) {
  const text = String(value ?? "");
  if (!re.test(text)) throw bad();
  return text;
}

export const lit = {
  uuid: (value) => `'${checked(value, UUID_RE).toLowerCase()}'::uuid`,
  // a user id or "" (no session): the text form app.user_id holds
  userText: (value) => (value === "" || value == null ? "''" : `'${checked(value, UUID_RE).toLowerCase()}'`),
  guildRef: (value) => `'${checked(value, REF_RE)}'`,
  runner: (value) => `'${checked(value, RUNNER_RE)}'`,
  sha256: (value) => `'${checked(value, SHA256_RE)}'`,
  base64: (value) => `'${checked(value, BASE64_RE)}'`,
  int: (value) => {
    if (!Number.isSafeInteger(value)) throw bad();
    return String(value);
  },
  // bytes as decode('<hex>', 'hex'): hex digits only
  bytes: (value) => `decode('${Buffer.from(value).toString("hex")}', 'hex')`,
};

export function isGuildRef(value) {
  return REF_RE.test(String(value ?? ""));
}
