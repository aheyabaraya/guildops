// Queue refusals (038/044/052 SQL codes, thrown by lib/data/ingest-postgres.js) -> the intake answer [code, status].
// Shared by the one-request upload (app/g/[guild]/intake) and the chunked upload (app/g/[guild]/intake/upload).
export const QUEUE_REFUSALS = Object.freeze({
  not_staff: ["intake_forbidden", 403],
  actor_mismatch: ["intake_forbidden", 403],
  demo_guild: ["intake_forbidden", 403],
  unknown_guild: ["intake_not_found", 404],
  job_active: ["intake_job_active", 409],
  too_many_files: ["intake_too_many_files", 409],
  file_empty: ["intake_file_rejected", 400],
  file_too_large: ["intake_file_rejected", 400],
  not_xlsx: ["intake_file_rejected", 400],
  runner_unset: ["intake_runner_unset", 503], // GUILDOPS_JOB_RUNNER is set but not a runner name (044): nothing queued
  bad_runner: ["intake_runner_unset", 503],
  // chunked upload (052)
  bad_sha256: ["intake_file_rejected", 400],
  zip_rejected: ["intake_file_rejected", 400],
  too_many_uploads: ["intake_too_many_uploads", 409],
  upload_unknown: ["intake_upload_unknown", 404],
  bad_chunk: ["intake_upload_bad_chunk", 400],
  upload_incomplete: ["intake_upload_incomplete", 409],
  upload_hash_mismatch: ["intake_upload_corrupt", 409],
});

export function queueRefusal(err) {
  return QUEUE_REFUSALS[err?.code] || ["intake_failed", 400];
}
