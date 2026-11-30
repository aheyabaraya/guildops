// Web upload -> job server queue (plan 23). The bytes go through one security-definer function (038, 044); the app role
// has no access to ingest_files. The panel reads the newest ingest_jobs row and its issues through the 027 RLS (staff only).
// Every upload names the runner of the job server this face wakes (044): only that server claims it.
import { isRunner, jobRunner } from "../jobs/wake.js";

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
  const out = new Error(code || "queue_failed");
  out.code = code || "queue_failed";
  return out;
}

export function ingestPostgresMethods(asUser) {
  return {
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
    async latestIngestJob({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const jobs = await tx`
          select id, status, step, run_id, summary, fresh_classify, rerun_of, runner, created_at, updated_at
          from guildops_v07.ingest_jobs
          where guild_id = guildops_v07.guild_uuid(${guildId})
          order by created_at desc, id desc
          limit 1
        `;
        const job = jobs[0];
        if (!job) return null;
        const issues = await tx`
          select kind, node, severity, guild_apply, retry, message, code, tab_index, cells, count
          from guildops_v07.ingest_issues
          where job_id = ${job.id}::uuid and guild_id = guildops_v07.guild_uuid(${guildId})
          order by id
        `;
        return { ...job, issues: [...issues] };
      });
    },
  };
}
