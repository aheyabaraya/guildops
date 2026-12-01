// Web upload -> job server queue (plan 23). The bytes go through one security-definer function (038, 044); the app role
// has no access to ingest_files. The panel reads the newest ingest_jobs row and its issues through the 027 RLS (staff only).
// Every upload names the runner of the job server this face wakes (044): only that server claims it.
import { isJobId } from "../jobs/db-view.js";
import { isRunner, jobRunner } from "../jobs/wake.js";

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

export function ingestPostgresMethods(asUser) {
  const methods = {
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
    async latestIngestJob({ guildId, userId }) {
      return (await methods.ingestJobs({ guildId, userId, limit: 1 })).job;
    },
  };
  return methods;
}
