import { itemCountsLine } from "../../lib/jobs/actions.js";
import { jobStatusText } from "../../lib/jobs/db-view.js";

// The one line above the upload form: the newest job's state and its recorded lines split the way the 접수 작업
// panel groups them (처리할 것 · 알아 둘 것 · 끝난 것). Same source as the panel, so the two never disagree.
export function JobLine({ job }) {
  if (!job) return null;
  const counts = itemCountsLine(job);
  return (
    <p id="intake-job-line" className="intake-job-line">
      <span className="badge">{`접수 작업 · ${jobStatusText(job.status)}`}</span>
      {counts ? ` ${counts}` : ""}
    </p>
  );
}
