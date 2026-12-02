import { itemCountsLine } from "../../lib/jobs/actions.js";
import { jobStatusText } from "../../lib/jobs/db-view.js";
import { JobLive } from "./JobLive.js";

// The one line above the upload form: the newest job's state and its recorded lines split the way the 접수 작업
// panel groups them (처리할 것 · 알아 둘 것 · 끝난 것). Same source as the panel, so the two never disagree.
// While the job is queued or running the line below it says what it is doing and counts the seconds, so a job that
// takes a while shows it is moving (2026-12-01 re-test: 21 s of "분석 중" with no step and no seconds, because the
// live line only existed inside the closed 접수 작업 fold). `guild` and `role` are for the status read it polls.
export function JobLine({ job, guild, role }) {
  if (!job) return null;
  const counts = itemCountsLine(job);
  const unfinished = job.status === "queued" || job.status === "running";
  return (
    <>
      <p id="intake-job-line" className="intake-job-line">
        <span className="badge">{`접수 작업 · ${jobStatusText(job.status)}`}</span>
        {counts ? ` ${counts}` : ""}
      </p>
      {unfinished && guild && job.job_id ? (
        <JobLive
          id="intake-job-live"
          className="sub intake-job-live"
          guild={guild}
          role={role}
          jobId={job.job_id}
          status={job.status}
          step={job.step}
          startedAt={job.status === "queued" ? job.queued_started_at : job.step_started_at}
          initialSeconds={job.status === "queued" ? job.queued_seconds : job.step_seconds}
        />
      ) : null}
    </>
  );
}
