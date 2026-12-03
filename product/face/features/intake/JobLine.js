import { nodeProgress } from "./live-words.js";
import { JobLive } from "./JobLive.js";

// Step 1 of 시트 넣기: everyday words, elapsed seconds, and a 9-step bar. A finished job has no line here.
export function JobLine({ job, guild, role }) {
  if (!job) return null;
  const unfinished = job.status === "queued" || job.status === "running";
  if (!unfinished) return null;
  const progress = nodeProgress(job.step);
  const queued = job.status === "queued";
  return (
    <>
      {guild && job.job_id ? (
        <JobLive
          plain
          id="intake-job-live"
          className="sub intake-job-live"
          guild={guild}
          role={role}
          jobId={job.job_id}
          status={job.status}
          step={job.step}
          startedAt={queued ? job.queued_started_at : job.step_started_at}
          initialSeconds={queued ? job.queued_seconds : job.step_seconds}
        />
      ) : null}
      {queued ? (
        <progress id="intake-job-progress" max={progress.max} />
      ) : (
        <progress id="intake-job-progress" max={progress.max} value={progress.value} />
      )}
    </>
  );
}
