# Plan 23: web upload → job server queue

Status: implemented on branch `claude/upload-queue-63b09c` (2026-11-30), not merged. NEXT.md step 3. Implemented directly by Claude (no Grok), as the supervisor session asked.

## Goal

An operator or approver uploads a `.xlsx` on the web face. The face stores the bytes in `guildops_v07.ingest_files`, queues one `ingest_jobs` row (`workbook_ref = 'ingest_files:<id>'`), and calls the job server once to wake it. The job server requeues stale running jobs, deletes expired uploads, and drains the queue. The intake job panel (B4) reads that job's status, step and issues from the database.

## Decisions (with reasons)

### D-a. Old in-Node intake parse: kept as the fallback, not the default

When the store can queue (Postgres backend) **and** a job server is configured (`GUILDOPS_JOB_URL` + `GUILDOPS_JOB_TOKEN`), an upload goes to the queue. Otherwise (fixture backend, local demo, the Vercel preview before min deploys Modal) the old path runs: parse in Node → `sheet_intakes`/`sheet_tabs` → place → commit.

Reasons:
- The job server is not deployed (NEXT step 1). Replacing the old path now would leave the only working intake on the preview with jobs that sit in `queued` forever.
- The fixture backend has no `ingest_files`; the existing intake screen tests and the screenshots run there.
- The old path stores tab cells (`sheet_tabs.cells`), which D91 does not want long term. Removing it is a separate step after the real-guild QA (NEXT step 4) shows the queued path end to end on the deployed server. That removal is a follow-up, not part of this plan.
- The `place`/`commit`/`decide`/`template` actions stay operator-only and unchanged.

### D-b. Wake and Modal scale to zero: drain inside the wake request, requeue as the safety net

A worker thread is not a request, so Modal may stop the container `SCALEDOWN_SECONDS` (600 s) after the last request even while the thread runs a graph. Handling:

1. `POST /jobs/wake` (token) does housekeeping first: `ingest_requeue_stale(10)` and `ingest_files_expire()` through new store methods `requeue_stale(minutes)` and `expire_files()`.
2. Then it **drains inside the request**: it claims and runs queued jobs one after another until the queue is empty or the drain deadline passes (`GUILDOPS_WAKE_DRAIN_SECONDS`, default 780 s, below the 900 s Modal request timeout). No new job starts after the deadline; a started job runs to its end. While the request is open, Modal counts it as an active input and does not scale the container down.
3. One job at a time per container: the wake drain and the background worker thread share one lock. If the worker thread is mid-job when a wake arrives, the drain waits for the lock (keeping the request, and so the container, alive) and then continues. Only one wake drains at a time: a wake that arrives while another drains does the housekeeping and answers at once (`draining: true`), so repeated panel opens never pile up held requests against the Modal `max_inputs` (16) that the record routes also need.
4. The face does not wait for the drain. It calls wake with a short timeout (2.5 s) and reads the outcome: `sent` (2xx before the timeout), `pending` (timed out: a cold start or a drain in progress), `failed` (connection error or non-2xx), `off` (no job server configured). In every case the job stays `queued` in the database; the answer only changes the sentence on the screen.
5. Safety net, for a container stopped mid-run anyway (a client disconnect that ends the input, a run longer than the deadline window, a crash): the job stays `running`; the next wake requeues it once it has not moved for 10 minutes (at most three attempts, then `failed`, visible on the panel). The "next wake" has three triggers: another upload, the rerun button, and **opening the intake panel while the newest job is `queued` or `running`** (the page sends one wake after the response with `after()`, so nobody has to re-upload to unstick a job).

Not chosen: a separate Modal function spawned per wake (a second container would race the per-guild calc files on the shared Volume, the reason `max_containers` is 1), and a keep-warm container (`min_containers=1`, paid all day; min chose scale to zero on 2026-11-30).

Unverified until min deploys: whether Modal ends the input when the face's short-timeout client disconnects. If it does, step 5 covers it.

### D-c. SQL: one new security-definer function, migration 038

`guildops_v07.ingest_enqueue_upload(p_guild text, p_actor uuid, p_bytes bytea) returns jsonb` (`{job_id, file_id, sha256}`), execute granted to `guildops_app` only. It refuses: `actor_mismatch` (p_actor ≠ `app.user_id`), `unknown_guild`, `demo_guild`, `not_staff` (caller is not operator/approver of **that** guild, so another guild's member is refused), `file_empty`, `file_too_large` (> 10 MiB), `not_xlsx` (no zip header), `job_active` (a queued or running job already exists for the guild), `too_many_files` (five or more stored uploads for the guild). It hashes the bytes in SQL, takes a per-guild advisory lock so two uploads cannot both pass `job_active`, and writes the file and the job in one statement block. The face never reads `ingest_files`.

The panel reads `ingest_jobs`/`ingest_issues` directly through the existing 027 RLS (staff of that guild only); no new read function.

## Files

- `product/db/v07/038_upload_queue.sql` (new), `product/service/v07_apply.py` (add 038), `product/db/v07/README.md`.
- `ax-agent/jobserver/pgstore.py`: add `requeue_stale`, `expire_files` (no change to `PsqlRunner`).
- `ax-agent/jobserver/store.py`: the same two methods for the local SQLite store.
- `ax-agent/jobserver/worker.py`: `drain(store, settings, deadline, lock)`; `Worker` takes the shared lock.
- `ax-agent/jobserver/app.py`: `POST /jobs/wake`, `Settings.wake_drain_seconds`, shared lock on `app.state`.
- `ax-agent/jobserver/modal_app.py`, `ax-agent/pipeline/__main__.py`: pass the shared lock to the worker; docstring update.
- `product/face/app/g/[guild]/intake/route.js`: auth before body parse (401), upload roles operator+approver, queue path, wake.
- `product/face/lib/jobs/wake.js` (new), `product/face/lib/data/ingest-postgres.js` (new: `queueUpload`, `latestIngestJob`), `product/face/lib/data/postgres.js` (spread the methods).
- `product/face/lib/jobs/db-view.js` (new: job row → panel view), `product/face/app/g/[guild]/page.js` (read the DB job, wake after render when unfinished).
- `product/face/features/intake/JobsPanel.js` (queued/running labels, current step), `product/face/components/IntakeScreen.js` (queued answer → notice + reload).
- Tests listed below. Docs per the AGENTS.md PR checklist.

## Done conditions (tests that fail the bad case)

Python, job server (`product/bin/ax-pipeline test`; the Postgres ones need `GUILDOPS_V07_LOCAL_DSN` with 001–038):
- `test_jobserver.WakeTest`: `test_wake_needs_token` (no token → 401, nothing claimed), `test_wake_drains_queue` (two queued jobs → both finished in the wake answer), `test_wake_stops_starting_jobs_after_deadline` (deadline 0 → still queued), `test_wake_waits_for_running_worker_job` (lock held by the worker → the wake waits, then runs), `test_a_second_wake_while_one_drains_returns_at_once`, `test_wake_requeues_a_job_stopped_mid_run` (SQLite store), `test_wake_with_unreachable_store_is_503_and_runs_nothing`.
- `test_pgstore.WakeRecoveryTest`: `test_stale_running_job_is_requeued_and_run` (claimed, container stopped, 11 minutes → requeued and finished by the same wake), `test_third_stale_attempt_fails_visibly`, `test_fresh_running_job_is_left_alone`, `test_expired_file_removed_and_rerun_refused` (409 `file_expired`), `test_queued_job_without_file_fails` (`failed`/`file_missing`, never confirmed).

SQL (`product/service/test_v07_upload_queue_remote.py`, local Postgres only): `test_operator_and_approver_can_queue`, `test_member_refused`, `test_other_guild_refused`, `test_actor_mismatch_refused`, `test_demo_guild_refused`, `test_oversize_and_non_zip_refused`, `test_second_upload_while_active_refused`, `test_too_many_stored_files_refused`, `test_app_role_cannot_read_files`.

Face, through the shipped Next server (route files use bundler-style imports, so node cannot import them directly):
- `product/service/test_face_upload_queue.py` (Postgres backend, dev role switch off, fake job server on 127.0.0.1): `test_operator_upload_queues_one_job_and_a_file_and_wakes_once`, `test_approver_upload_queues`, `test_member_upload_is_403_and_stores_nothing`, `test_other_guild_operator_is_403_and_stores_nothing`, `test_no_session_is_401_even_with_a_broken_body`, `test_oversize_and_non_zip_are_refused_and_store_nothing`, `test_second_upload_while_active_is_409`, `test_wake_failure_keeps_the_job_queued` (500 → `failed`, no answer → `pending`, row still `queued`), `test_panel_reads_the_jobs_status_step_and_issues` (queued → one wake after the page, running step, needs_review + `classification_failed` → rerun form, `wrong_cell` only → no rerun form, member → no panel).
- `product/service/test_face_intake.py::test_upload_without_session_or_role_is_401` (fixture face).
- `node --test`: `lib/jobs/wake.test.mjs` (off / sent / failed on 401·500·closed port / pending on timeout / every notice says the job stays queued), `lib/jobs/db-view.test.mjs` (rerun only for needs_review with classification_failed or model_failed; failed has no rerun; queued and running show the step).

Note on 401: with the local dev role switch on (fixture face), the role hint travels inside the form body, so an unreadable body there stays 400 `intake_file_rejected`. Deployed (switch off) a POST without a session is 401 before the body is read.

End to end, once (recorded in the PR): throwaway local Postgres with 001–038, local `product/bin/ax-pipeline serve` with `GUILDOPS_JOB_DB_DSN` (worker role), local face on the Postgres backend, a synthetic workbook from `examples/` only: upload in the browser → job queued → wake → analysis result → panel shows status and issues. 375 px check of the intake screen (D63).

## Out of scope

- Removing the old in-Node intake path (follow-up after real-guild QA).
- `product/face/features/operator-chat/` (S2), auction/result components and `lib/data/face-read-fixture.js` (S3), `product/bin/guildops-wire-worker` (S0), restructuring `PsqlRunner`.
- Remote SQL, Modal or Vercel deploy, any real workbook, `var/`, screenshots, `.env`.
- A scheduled wake (cron). The panel-open wake covers the stuck-job case without one; a cron is a min decision like the photo purge cron.
