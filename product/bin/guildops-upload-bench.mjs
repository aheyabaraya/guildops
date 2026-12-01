// Upload speed bench (2026-12-01): the real 시트 넣기 route (`next dev` of a face folder) against a localhost database,
// through a TCP proxy that adds a round-trip delay (to estimate a remote pooler) and counts round trips.
// Synthetic only: a throwaway guild, one synthetic operator and session, random zip bytes; all removed at the end.
// Run through product/bin/guildops-upload-bench (it checks the DSN is localhost). Options:
//   --face DIR   the face folder to run (default product/face; an older checkout's face to compare)
//   --rtt MS     added round-trip time between the face and the database (default 0)
//   --runs N     measured uploads per size (default 3)
//   --port P     next dev port (default 3990)
import { spawn } from "node:child_process";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { createServer as createHttp } from "node:http";
import { createServer as createTcp, connect } from "node:net";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const arg = (name, fallback) => {
  const at = process.argv.indexOf(`--${name}`);
  return at > 0 ? process.argv[at + 1] : fallback;
};
const FACE = resolve(arg("face", resolve(ROOT, "product/face")));
const RTT = Math.max(0, Number(arg("rtt", 0)) || 0);
const RUNS = Math.max(1, Number(arg("runs", 3)) || 3);
const PORT = Number(arg("port", 3990)) || 3990;
const LOCAL = process.env.GUILDOPS_V07_LOCAL_DSN || "";
const requireFace = createRequire(resolve(ROOT, "product/face/package.json"));
const postgres = requireFace("postgres");
const { zipSync } = requireFace("fflate");

const db = new URL(LOCAL);
const admin = postgres(LOCAL, { max: 1, onnotice: () => {} });
const ZEUS_GAME = "aaaaaaaa-0001-4000-8000-000000000001";
const MiB = 1024 * 1024;

// --- the delay proxy: every chunk waits RTT/2 in each direction; a client chunk after a server chunk is a round trip
let roundTrips = 0;
const proxy = createTcp((client) => {
  const server = connect(Number(db.port || 5432), db.hostname);
  let last = "server";
  const pass = (from, to, dir) =>
    from.on("data", (chunk) => {
      if (dir === "up" && last === "server") {
        roundTrips += 1;
        if (process.env.BENCH_TRACE) console.error(`rt ${roundTrips}: ${chunk.toString("latin1").replace(/[^ -~]+/g, " ").slice(0, 140)}`);
      }
      last = dir === "up" ? "client" : "server";
      setTimeout(() => to.write(chunk), RTT / 2);
    });
  pass(client, server, "up");
  pass(server, client, "down");
  const end = () => {
    client.destroy();
    server.destroy();
  };
  client.on("error", end).on("close", end);
  server.on("error", end).on("close", end);
});
await new Promise((ok) => proxy.listen(0, "127.0.0.1", ok));

// --- a job server whose wake drains (answers late), like ax-agent/jobserver
const jobs = createHttp((req, res) => {
  if (req.url === "/jobs/wake") setTimeout(() => res.end('{"ok":true}'), 5000);
  else res.end("{}");
});
await new Promise((ok) => jobs.listen(0, "127.0.0.1", ok));

// --- synthetic guild, operator, session
const slug = `g-bench-${randomBytes(4).toString("hex")}`;
const [guild] = await admin`insert into guildops_v07.guilds (game_id, name, is_demo, slug) values (${ZEUS_GAME}::uuid, ${slug}, false, ${slug}) returning id`;
const userId = randomUUID();
await admin`insert into guildops_v07.users (id, display_name) values (${userId}::uuid, 'synthetic-bench-operator')`;
await admin`insert into guildops_v07.memberships (user_id, guild_id, role) values (${userId}::uuid, ${guild.id}::uuid, 'operator')`;
const token = randomBytes(24).toString("hex");
await admin`insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at)
  values (${userId}::uuid, ${createHash("sha256").update(token, "utf8").digest()}, 'invite', now() + interval '1 hour')`;

async function cleanup() {
  await admin`delete from guildops_v07.ingest_uploads where guild_id = ${guild.id}::uuid`;
  await admin`delete from guildops_v07.ingest_jobs where guild_id = ${guild.id}::uuid`;
  await admin`delete from guildops_v07.ingest_files where guild_id = ${guild.id}::uuid`;
}

// --- the face
const appDsn = `postgres://guildops_app@127.0.0.1:${proxy.address().port}/${db.pathname.slice(1)}`;
const dev = spawn(resolve(FACE, "node_modules/.bin/next"), ["dev", "-p", String(PORT), "-H", "127.0.0.1"], {
  cwd: FACE,
  env: {
    ...process.env,
    GUILDOPS_DATABASE_URL: appDsn,
    GUILDOPS_FACE_BACKEND: "postgres",
    GUILDOPS_JOB_URL: `http://127.0.0.1:${jobs.address().port}`,
    GUILDOPS_JOB_TOKEN: "bench",
    GUILDOPS_JOB_RUNNER: "bench",
    NEXT_TELEMETRY_DISABLED: "1",
  },
  stdio: ["ignore", "pipe", "pipe"],
});
await new Promise((ok, fail) => {
  const timer = setTimeout(() => fail(new Error("next dev did not start")), 120000);
  dev.stdout.on("data", (d) => String(d).includes("Ready") && (clearTimeout(timer), ok()));
  dev.on("exit", () => fail(new Error("next dev exited")));
});

const base = `http://127.0.0.1:${PORT}`;
const headers = { origin: base, cookie: `go_session=${token}` };
const url = (step, extra = {}) => `${base}/g/${slug}/intake/upload?${new URLSearchParams({ step, ...extra })}`;
async function call(step, extra, body, type) {
  const before = roundTrips;
  const t = performance.now();
  const res = await fetch(url(step, extra), { method: "POST", headers: { ...headers, "content-type": type }, body });
  const text = await res.text();
  let json = {};
  try {
    json = JSON.parse(text);
  } catch {
    // an HTML refusal page
  }
  return { step, status: res.status, body: json, ms: performance.now() - t, rt: roundTrips - before };
}

function book(size) {
  const parts = { "[Content_Types].xml": new TextEncoder().encode("<Types/>"), "xl/workbook.xml": new TextEncoder().encode("<workbook/>") };
  parts["xl/media/synthetic.bin"] = [new Uint8Array(randomBytes(Math.max(1, size - 400))), { level: 0 }];
  return Buffer.from(zipSync(parts));
}

async function pieces(bytes) {
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  const steps = [await call("begin", {}, JSON.stringify({ name: "synthetic.xlsx", size: bytes.length, sha256 }), "application/json")];
  const up = steps[0].body.upload;
  if (!up) return steps;
  for (let seq = 0; seq < up.chunkCount; seq += 1) {
    steps.push(await call("chunk", { upload: up.id, seq: String(seq) }, bytes.subarray(seq * up.chunkBytes, (seq + 1) * up.chunkBytes), "application/octet-stream"));
  }
  steps.push(await call("finish", {}, JSON.stringify({ upload: up.id }), "application/json"));
  return steps;
}

async function whole(bytes) {
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  return [await call("whole", { name: "synthetic.xlsx", sha256 }, bytes, "application/octet-stream")];
}

const rows = [];
try {
  await cleanup();
  await pieces(book(12 * 1024)); // compiles the route
  await cleanup();
  const plans = [
    ["12 KB in pieces", () => pieces(book(12 * 1024))],
    ["12 KB whole", () => whole(book(12 * 1024))],
    ["3 MiB in pieces", () => pieces(book(3 * MiB))],
  ];
  for (const [label, run] of plans) {
    for (let i = 0; i < RUNS; i += 1) {
      await cleanup();
      const steps = await run();
      rows.push({ label, steps });
    }
  }
} finally {
  await cleanup().catch(() => {});
  await admin`delete from guildops_v07.sessions where user_id = ${userId}::uuid`.catch(() => {});
  await admin`delete from guildops_v07.memberships where guild_id = ${guild.id}::uuid`.catch(() => {});
  await admin`delete from guildops_v07.guilds where id = ${guild.id}::uuid`.catch(() => {});
  await admin`delete from guildops_v07.users where id = ${userId}::uuid`.catch(() => {});
  dev.kill("SIGTERM");
  proxy.close();
  jobs.close();
  await admin.end({ timeout: 1 });
}

console.log(`face ${FACE.replace(ROOT + "/", "")}, added round trip ${RTT} ms, ${RUNS} runs each (median)`);
const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
for (const label of [...new Set(rows.map((r) => r.label))]) {
  const runs = rows.filter((r) => r.label === label);
  const first = runs[0].steps;
  if (first.length === 1 && first[0].status === 400) {
    console.log(`${label}: not on this face (${first[0].body.code || first[0].status})`);
    continue;
  }
  const byStep = new Map();
  for (const run of runs) {
    run.steps.forEach((s, i) => {
      const key = `${i}:${s.step}`;
      if (!byStep.has(key)) byStep.set(key, []);
      byStep.get(key).push(s);
    });
  }
  const parts = [...byStep.entries()].map(([key, xs]) => `${key.split(":")[1]} ${Math.round(median(xs.map((x) => x.ms)))} ms/${median(xs.map((x) => x.rt))} rt (${xs[0].status})`);
  const total = median(runs.map((r) => r.steps.reduce((n, s) => n + s.ms, 0)));
  const rt = median(runs.map((r) => r.steps.reduce((n, s) => n + s.rt, 0)));
  console.log(`${label}: total ${Math.round(total)} ms, ${rt} round trips | ${parts.join(" | ")}`);
}
process.exit(0);
