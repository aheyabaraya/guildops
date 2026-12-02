// Web upload -> job server queue (plan 23). The bytes go through one security-definer function (038, 044); the app role
// has no access to ingest_files. The panel reads the newest ingest_jobs row and its issues through the 027 RLS (staff only).
// Every upload names the runner of the job server this face wakes (044): only that server claims it.
import { isJobId } from "../jobs/db-view.js";
import { isRunner, jobRunner } from "../jobs/wake.js";
import { lit } from "./sql-literal.js";

const JOB_LIST_LIMIT = 10;

const QUEUE_CODES = [
  "runner_unset",
  "bad_runner",
  "actor_mismatch",
  "unknown_guild",
  "demo_guild",
  "not_staff",
  "file_empty",
  "file_too_large",
  "not_xlsx",
  "job_active",
  "too_many_files",
  // chunked upload (052)
  "too_many_uploads",
  "upload_unknown",
  "upload_incomplete",
  "upload_hash_mismatch",
  "bad_chunk",
  "bad_sha256",
];

function queueError(err) {
  const text = `${err?.message || ""} ${err?.cause?.message || ""}`;
  const code = QUEUE_CODES.find((item) => text.includes(item));
  // An unknown refusal used to vanish into "intake_failed" with nothing in the log (QA 2026-12-01).
  // The Postgres code and message carry no workbook bytes; the bytes are a bind parameter.
  if (!code) console.error(`[intake] queue_failed pg=${err?.code || err?.cause?.code || "?"} ${String(text).trim().slice(0, 200)}`);
  const out = new Error(code || "queue_failed");
  out.code = code || "queue_failed";
  return out;
}

function refuse(code) {
  const err = new Error(code);
  err.code = code;
  return err;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function parseJson(raw) {
  return typeof raw === "string" ? JSON.parse(raw) : raw;
}

// Upload steps for a session cookie in one statement batch each (speed, 2026-12-01): role, the session's user
// (find_session: not revoked, not expired), and the step, sent as one simple query (one implicit transaction, one
// round trip). The actor passed to the 052/044 function is the session's user only when that user is the operator of
// the URL's guild (D100, 2026-12-02: the approver does not upload sheets) and the guild is not a demo; otherwise NULL, the function refuses (actor_mismatch) and
// nothing is kept. A refusal of that kind is then told apart (no session -> no_session, not staff -> not_member) by
// one more read. Values enter the text only through lib/data/sql-literal.js.
const SESSION_REFUSALS = ["actor_mismatch", "not_staff", "demo_guild", "unknown_guild"];

function sessionUser(tokenHash) {
  return `select set_config('app.user_id', coalesce((select s.user_id::text from guildops_v07.find_session(${lit.bytes(tokenHash)}) s limit 1), ''), true) as uid`;
}

function staffActor(guildId) {
  return `(select m.user_id from guildops_v07.memberships m join guildops_v07.guilds g on g.id = m.guild_id
    where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid
      and m.guild_id = guildops_v07.guild_uuid(${lit.guildRef(guildId)})
      and m.role = 'operator' and not coalesce(g.is_demo, false)
    limit 1)`;
}

// runBatch(text) -> postgres.js results, one per statement (simple protocol); null when the store has none (tests).
export function ingestPostgresMethods(asUser, runBatch = null) {
  async function batch(tokenHash, guildId, body) {
    if (!runBatch) throw refuse("session_path_off");
    const results = await runBatch(`set local role guildops_app;\n${sessionUser(tokenHash)};\n${body}`);
    return results[results.length - 1] || [];
  }
  // A refusal that a missing session or role explains becomes that answer; any other stays the step's own.
  async function explain(err, tokenHash, guildId) {
    const text = `${err?.message || ""} ${err?.cause?.message || ""}`;
    if (!SESSION_REFUSALS.some((code) => text.includes(code))) return queueError(err);
    let results;
    try {
      results = await runBatch(
        `set local role guildops_app;\n${sessionUser(tokenHash)};\n` +
          `select m.role, coalesce(g.is_demo, false) as is_demo from guildops_v07.memberships m
            join guildops_v07.guilds g on g.id = m.guild_id
            where m.user_id = nullif(current_setting('app.user_id', true), '')::uuid and m.guild_id = guildops_v07.guild_uuid(${lit.guildRef(guildId)})
            limit 1`,
      );
    } catch {
      return queueError(err);
    }
    if (!results[1]?.[0]?.uid) return refuse("no_session");
    const member = results[2]?.[0];
    if (!member || member.is_demo || member.role !== "operator") return refuse("not_member");
    return queueError(err);
  }
  async function step(tokenHash, guildId, body) {
    try {
      return await batch(tokenHash, guildId, body);
    } catch (err) {
      if (err?.code === "bad_literal" || err?.code === "session_path_off") throw err;
      throw await explain(err, tokenHash, guildId);
    }
  }
  const methods = {
    sessionUploads: Boolean(runBatch),
    async beginUploadAs({ tokenHash, guildId, size, sha256 }) {
      if (!/^[0-9a-f]{64}$/.test(String(sha256 || ""))) throw refuse("bad_sha256");
      const rows = await step(
        tokenHash,
        guildId,
        `select guildops_v07.ingest_upload_begin(${lit.guildRef(guildId)}, ${staffActor(guildId)}, ${lit.int(Number(size))}, ${lit.sha256(sha256)}) as r`,
      );
      const out = parseJson(rows[0]?.r);
      return { uploadId: String(out.upload_id), chunkBytes: Number(out.chunk_bytes), chunkCount: Number(out.chunk_count), size: Number(out.size) };
    },
    async putUploadChunkAs({ tokenHash, guildId, uploadId, seq, bytes }) {
      if (!UUID_RE.test(String(uploadId || ""))) throw refuse("upload_unknown");
      if (!Number.isInteger(seq) || seq < 0) throw refuse("bad_chunk");
      const b64 = Buffer.from(bytes).toString("base64");
      const rows = await step(
        tokenHash,
        guildId,
        `select guildops_v07.ingest_upload_chunk(${lit.uuid(uploadId)}, ${staffActor(guildId)}, ${lit.int(seq)}, ${lit.base64(b64)}) as r`,
      );
      const out = parseJson(rows[0]?.r);
      return { seq: Number(out.seq), received: Number(out.received), size: Number(out.size) };
    },
    // Two batches: the zip tail is checked in Node before the finish queues anything; a refused zip drops the upload.
    async finishUploadAs({ tokenHash, guildId, uploadId, inspectTail, runner = jobRunner() }) {
      if (!isRunner(runner)) throw refuse("runner_unset");
      if (!UUID_RE.test(String(uploadId || ""))) throw refuse("upload_unknown");
      const tails = await step(tokenHash, guildId, `select tail, tail_offset from guildops_v07.ingest_upload_tail(${lit.uuid(uploadId)}, ${staffActor(guildId)})`);
      try {
        inspectTail(Buffer.from(tails[0]?.tail || []), Number(tails[0]?.tail_offset || 0));
      } catch {
        await step(tokenHash, guildId, `select guildops_v07.ingest_upload_abort(${lit.uuid(uploadId)}, ${staffActor(guildId)})`).catch(() => {});
        throw refuse("zip_rejected");
      }
      const rows = await step(
        tokenHash,
        guildId,
        `select guildops_v07.ingest_upload_finish(${lit.uuid(uploadId)}, ${staffActor(guildId)}, ${lit.runner(runner)}) as r`,
      );
      const out = parseJson(rows[0]?.r);
      return { jobId: String(out.job_id), fileId: String(out.file_id), runner: out.runner ?? null };
    },
    // A file of at most one piece (1 MiB) in one batch: the 044 queue function directly (base64 text, decoded in SQL).
    async queueUploadAs({ tokenHash, guildId, bytes, runner = jobRunner() }) {
      if (!isRunner(runner)) throw refuse("runner_unset");
      const b64 = Buffer.from(bytes).toString("base64");
      const rows = await step(
        tokenHash,
        guildId,
        `select guildops_v07.ingest_enqueue_upload(${lit.guildRef(guildId)}, ${staffActor(guildId)}, decode(${lit.base64(b64)}, 'base64'), ${lit.runner(runner)}) as r`,
      );
      const out = parseJson(rows[0]?.r);
      return { jobId: String(out.job_id), fileId: String(out.file_id), runner: out.runner ?? null };
    },
    async beginUpload({ guildId, actorId, size, sha256 }) {
      try {
        return await asUser(actorId, async (tx) => {
          const rows = await tx`
            select guildops_v07.ingest_upload_begin(${guildId}, ${actorId || null}::uuid, ${Number(size)}::integer, ${String(sha256 || "")}) as r
          `;
          const out = parseJson(rows[0]?.r);
          return { uploadId: String(out.upload_id), chunkBytes: Number(out.chunk_bytes), chunkCount: Number(out.chunk_count), size: Number(out.size) };
        });
      } catch (err) {
        throw queueError(err);
      }
    },
    async putUploadChunk({ actorId, uploadId, seq, bytes }) {
      if (!UUID_RE.test(String(uploadId || ""))) throw refuse("upload_unknown");
      if (!Number.isInteger(seq) || seq < 0) throw refuse("bad_chunk");
      const b64 = Buffer.from(bytes).toString("base64");
      try {
        return await asUser(actorId, async (tx) => {
          const rows = await tx`
            select guildops_v07.ingest_upload_chunk(${uploadId}::uuid, ${actorId || null}::uuid, ${seq}::integer, ${b64}) as r
          `;
          const out = parseJson(rows[0]?.r);
          return { seq: Number(out.seq), received: Number(out.received), size: Number(out.size) };
        });
      } catch (err) {
        throw queueError(err);
      }
    },
    // inspectTail(tail, offset) throws to refuse the zip (QUEUE_ZIP_LIMITS); the upload is then dropped, nothing queued.
    async finishUpload({ actorId, uploadId, inspectTail, runner = jobRunner() }) {
      if (!isRunner(runner)) throw refuse("runner_unset");
      if (!UUID_RE.test(String(uploadId || ""))) throw refuse("upload_unknown");
      let zipRefused = null;
      let queued;
      try {
        queued = await asUser(actorId, async (tx) => {
          const tails = await tx`
            select tail, tail_offset from guildops_v07.ingest_upload_tail(${uploadId}::uuid, ${actorId || null}::uuid)
          `;
          try {
            inspectTail(Buffer.from(tails[0]?.tail || []), Number(tails[0]?.tail_offset || 0));
          } catch (err) {
            zipRefused = err;
            await tx`select guildops_v07.ingest_upload_abort(${uploadId}::uuid, ${actorId || null}::uuid)`;
            return null;
          }
          const rows = await tx`
            select guildops_v07.ingest_upload_finish(${uploadId}::uuid, ${actorId || null}::uuid, ${runner}::text) as r
          `;
          const out = parseJson(rows[0]?.r);
          return { jobId: String(out.job_id), fileId: String(out.file_id), runner: out.runner ?? null };
        });
      } catch (err) {
        throw queueError(err);
      }
      if (zipRefused) throw refuse("zip_rejected");
      return queued;
    },
    async queueUpload({ guildId, actorId, bytes, runner = jobRunner() }) {
      if (!isRunner(runner)) {
        // a GUILDOPS_JOB_RUNNER that is not a runner name: refuse rather than queue a job any server could take
        const err = new Error("runner_unset");
        err.code = "runner_unset";
        throw err;
      }
      try {
        return await asUser(actorId, async (tx) => {
          const rows = await tx`
            select guildops_v07.ingest_enqueue_upload(${guildId}, ${actorId || null}::uuid, ${bytes}, ${runner}::text) as r
          `;
          const raw = rows[0]?.r;
          const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
          return { jobId: String(parsed.job_id), fileId: String(parsed.file_id), runner: parsed.runner ?? null };
        });
      } catch (err) {
        throw queueError(err);
      }
    },
    // H3 (run 5, shot 91): the panel showed only the newest job. One read gives the short list (newest first) and the
    // chosen job's row with its issues; jobId picks an older one. Both select by this guild's uuid on top of the 027 RLS
    // (staff of the guild only), so another guild's job id finds nothing rather than another guild's row.
    async ingestJobs({ guildId, userId, jobId = null, limit = JOB_LIST_LIMIT }) {
      const wanted = isJobId(jobId) ? String(jobId).toLowerCase() : null;
      const size = Math.max(1, Math.min(Number(limit) || JOB_LIST_LIMIT, JOB_LIST_LIMIT));
      return asUser(userId, async (tx) => {
        const list = await tx`
          select id, status, step, runner, rerun_of, summary->>'ran_on' as ran_on, created_at, updated_at
          from guildops_v07.ingest_jobs
          where guild_id = guildops_v07.guild_uuid(${guildId})
          order by created_at desc, id desc
          limit ${size}
        `;
        const pick = async (id) =>
          id
            ? tx`
                select id, status, step, run_id, summary, fresh_classify, rerun_of, runner, created_at, updated_at
                from guildops_v07.ingest_jobs
                where guild_id = guildops_v07.guild_uuid(${guildId}) and id = ${id}::uuid
              `
            : tx`
                select id, status, step, run_id, summary, fresh_classify, rerun_of, runner, created_at, updated_at
                from guildops_v07.ingest_jobs
                where guild_id = guildops_v07.guild_uuid(${guildId})
                order by created_at desc, id desc
                limit 1
              `;
        let job = (await pick(wanted))[0];
        // A job id from another guild (or a deleted one) is not shown; the newest job of this guild is, with a note.
        const missing = Boolean(wanted && !job);
        if (missing) job = (await pick(null))[0];
        if (!job) return { list: [...list], job: null, missing };
        const issues = await tx`
          select kind, node, severity, guild_apply, retry, message, code, tab_index, cells, count
          from guildops_v07.ingest_issues
          where job_id = ${job.id}::uuid and guild_id = guildops_v07.guild_uuid(${guildId})
          order by id
        `;
        return { list: [...list], job: { ...job, issues: [...issues] }, missing };
      });
    },
    // The panel's poll while a job is queued or running: one row, three columns, no summary and no issues. Same guild
    // filter and 027 RLS as ingestJobs. null when the id is not this guild's job.
    async ingestJobStatus({ guildId, userId, jobId }) {
      if (!isJobId(jobId)) return null;
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select id, status, step, created_at, updated_at
          from guildops_v07.ingest_jobs
          where guild_id = guildops_v07.guild_uuid(${guildId}) and id = ${String(jobId).toLowerCase()}::uuid
        `;
        return rows[0] || null;
      });
    },
    // 068 (D108): the guild's kept Google Sheets link for 시트 넣기, the operator only: when it was last fetched and how that
    // ended. Never the sheet id. null when there is none, or for anyone but the operator.
    async sheetLinkRead({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.ingest_sheet_link_read(${guildId}) as r`;
        const raw = rows[0]?.r;
        return raw ? parseJson(raw) : null;
      });
    },
    async latestIngestJob({ guildId, userId }) {
      return (await methods.ingestJobs({ guildId, userId, limit: 1 })).job;
    },
  };
  return methods;
}
