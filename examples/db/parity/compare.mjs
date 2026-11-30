// Fixture vs Postgres screen comparison (goals/streams/face-parity-fixture-postgres-2026-11-28.md).
// Reads the same five staff screens from two running faces (dev servers, non-production cookie name) and
// prints, per screen, the visible-text lines that differ. Synthetic data only; no secrets are read or written.
//
//   node examples/db/parity/compare.mjs <fixtureBase> <postgresBase> <postgresSessionToken(operator)> <postgresSessionToken(approver)>
//
// Set up (local scratch only): a Postgres with product/db/v07 001..037 applied, then seed.sql; `alter role guildops_app login`
// (face_read needs the connection to be that role); one session row per role:
//   insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at)
//   values ('cccccccc-0001-4000-8000-000000000001', extensions.digest('<op token>','sha256'), 'invite', now()+interval '1 day'),
//          ('cccccccc-0001-4000-8000-000000000002', extensions.digest('<ap token>','sha256'), 'invite', now()+interval '1 day');
// The Postgres face must start with GUILDOPS_DATABASE_URL=postgres://guildops_app@127.0.0.1:<port>/<db>.
// Run the live tests (they write drafts) on a different database, or rebuild this one first: stray drafts show up as differences.
//
// The fixture face runs with GUILDOPS_FACE_BACKEND=fixture GUILDOPS_FACE_DEV_ROLE=1 (roles by ?role=).
// Both faces run from the same `next build` (`next start`), on different ports.
// The Postgres face runs with GUILDOPS_DATABASE_URL pointing at the scratch database seeded by seed.sql;
// the tokens are inserted into guildops_v07.sessions by the caller (token_hash = sha256(token)).
import { argv, exit } from "node:process";

const [fixtureBase, pgBase, opToken, apToken] = argv.slice(2);
if (!fixtureBase || !pgBase || !opToken || !apToken) {
  console.error("usage: compare.mjs <fixtureBase> <postgresBase> <opToken> <apToken>");
  exit(2);
}

const SCREENS = [
  { name: "길드관리 · 분배 비율", role: "operator", path: "area=guild&tab=ratio" },
  { name: "보상 등록", role: "operator", path: "area=raid" },
  { name: "입찰 (총무)", role: "operator", path: "area=bid" },
  { name: "입찰 (구성원)", role: "member", path: "area=bid" },
  { name: "반영 대기", role: "approver", path: "area=approve" },
  { name: "시트 넣기", role: "operator", path: "area=intake" },
];

function visibleLines(html) {
  const body = html
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/<\/(p|div|li|tr|h\d|section|article|summary|details|label|button|a|span|td|th)>/gi, "\n")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<[^>]+>/g, " ");
  return body
    .split("\n")
    .map((line) => line.replace(/&amp;/g, "&").replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, " ").trim())
    .filter(Boolean)
    // the two data sets name the same synthetic guild and people differently
    .map((line) => line.replaceAll("synthetic-zeus-", "synthetic-").replaceAll("synthetic-guild", "제우스"))
    .map((line) => line.replace(/\b[ac]-[a-z]+(-[a-z]+)?\b/g, "<id>"))
    .map((line) => line.replace(/\d+시간 \d+분 남았어요/g, "<time> 남았어요"))
    // ids, dates and the live week are not product differences
    .map((line) => line.replace(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/g, "<id>"))
    .map((line) => line.replace(/\b\d{4}-\d{2}-\d{2}( – \d{4}-\d{2}-\d{2})?/g, "<date>"))
    .map((line) => line.replace(/\b\d{2}-\d{2}\b/g, "<md>"))
    // a seed hash or seed is random per database
    .map((line) => line.replace(/\b[0-9a-f]{64}\b/g, "<hex64>"))
    .map((line) => line.replace(/\d+시간 (뒤|남)/g, "<n>시간 $1"));
}

async function page(base, spec, token) {
  const isFixture = base === fixtureBase;
  const url = `${base}/g/g-zeus?${isFixture ? `role=${spec.role}&` : ""}${spec.path}`;
  const headers = {};
  // dev servers read go_session, production builds read __Host-go_session; send both
  if (!isFixture) headers.cookie = `go_session=${token(spec.role)}; __Host-go_session=${token(spec.role)}`;
  const res = await fetch(url, { headers, redirect: "manual" });
  return { status: res.status, html: res.status === 200 ? await res.text() : "" };
}

const tokenFor = (role) => (role === "approver" ? apToken : opToken);
let differing = 0;
for (const spec of SCREENS) {
  if (spec.role === "member") continue; // member sessions are not seeded in the Postgres scratch; covered by the operator view of the same cards
  const [a, b] = await Promise.all([page(fixtureBase, spec, tokenFor), page(pgBase, spec, tokenFor)]);
  if (a.status !== 200 || b.status !== 200) {
    console.log(`${spec.name}: HTTP fixture ${a.status}, postgres ${b.status}`);
    differing += 1;
    continue;
  }
  const left = visibleLines(a.html);
  const right = visibleLines(b.html);
  const rightSet = new Map();
  for (const line of right) rightSet.set(line, (rightSet.get(line) || 0) + 1);
  const onlyLeft = [];
  for (const line of left) {
    if (rightSet.get(line)) rightSet.set(line, rightSet.get(line) - 1);
    else onlyLeft.push(line);
  }
  const onlyRight = [];
  const leftSet = new Map();
  for (const line of left) leftSet.set(line, (leftSet.get(line) || 0) + 1);
  for (const line of right) {
    if (leftSet.get(line)) leftSet.set(line, leftSet.get(line) - 1);
    else onlyRight.push(line);
  }
  const same = onlyLeft.length === 0 && onlyRight.length === 0;
  console.log(`${spec.name}: fixture ${left.length} lines, postgres ${right.length} lines — ${same ? "same" : `differ (${onlyLeft.length} only in fixture, ${onlyRight.length} only in postgres)`}`);
  for (const line of onlyLeft) console.log(`  fixture  | ${line}`);
  for (const line of onlyRight) console.log(`  postgres | ${line}`);
  if (!same) differing += 1;
}
exit(differing ? 1 : 0);
