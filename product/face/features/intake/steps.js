import { jobItems, splitItems } from "../../lib/jobs/actions.js";

export const INTAKE_STEPS = ["가져오기", "시트 목록", "자리 확인", "넣기"];

// preview: local draft on IntakeScreen, job: the shell's db-view job, sending: a link/file is on the wire.
export function intakeStep({ preview = null, job = null, sending = false } = {}) {
  if (preview?.status === "committed") return 3;
  if (preview) return 2;
  if (sending) return 1;
  const status = job?.status;
  if (status === "queued" || status === "running") return 1;
  if (status === "failed") return 2;
  if (job) return splitItems(jobItems(job, {})).todo.length ? 2 : 3;
  return 0;
}
