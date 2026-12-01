---
name: guildops-walkthrough-qa
description: Run GuildOps end-to-end QA the way the 2026-11-30 final check did — a Haiku 5.5 session walks the app as a first-time operator, approver and member on the synthetic guild g-zeus (local face + local claude -p job server on the real ax-guildops DB), the supervisor uploads sheets, reads the notes, splits fixes into parallel sessions, merges, applies remote SQL, reruns, and publishes an HTML report. Use when min asks to test GuildOps end to end, rerun the walkthrough, check fixes as a real user, or produce the QA report.
---

# GuildOps walkthrough QA

The supervisor (this session) never clicks through the app itself. It prepares the run, starts a tester session, turns findings into fix sessions, merges and redeploys, reruns the tester, and keeps the report. Session note of the first use: `goals/streams/QA-2026-11-30.md`. Example report: `assets/report-example.html` (published as a claude.ai artifact). `scripts/…` below means `.claude/skills/guildops-walkthrough-qa/scripts/…`, run from the repo root.

## Hard rules

- Synthetic only. Use the guild `g-zeus` (slug) and synthetic workbooks (`examples/ax-agent/workbooks/zeus_power.py`). Other guilds in `ax-guildops` may hold real data: never open, capture or summarize them. Never use real workbooks, `var/` real data, names or amounts.
- Supabase CLI: GuildOps has its own login. min logs in once with `product/bin/guildops-supabase login` (browser, stored under the GuildOps profile only; `product/bin/guildops-wire-supabase` is the typed-token fallback). Run the CLI only through `product/bin/guildops-supabase` (hosted changes need `--yes`, reads `--read-only`), never a global `supabase login`.
- Secrets: never open `var/secrets/`, `.env*`, `product/db/supabase/.temp`, `~/.modal.toml`. Secret values are only typed by min in their own terminal (`guildops-wire-db --local-env`, `guildops-wire-worker [--skip-model-key] --local-env`). Invite URLs live only in `var/qa/haiku-invites.txt` (600); never paste them into chat, notes or reports.
- Merge, remote SQL and deploy only when min has said so in this session. The tester never changes code.
- Deploy path (Vercel → Modal) is a separate run; this skill tests the model path locally unless asked.

## 0. Preflight

1. Main is current: `git fetch && git merge --ff-only origin/main`. Dependencies: `product/face/node_modules` (`npm ci`) and `.venv` with `requirements-agent.txt`.
2. min has run the two wire scripts once (the file `var/secrets/remote-run.env` exists, mode 600; check existence only).
3. Start the local run in a terminal tab (port 3456 is often taken by other sessions; use 3466 and `localhost`):
   `GUILDOPS_FACE_PORT=3466 product/bin/guildops-remote-run` — wait for "job server … runner local" and "face: …3466". It builds first (about a minute).
4. Smoke: `curl -s http://127.0.0.1:8790/health` and `curl -s -o /dev/null -w "%{http_code}" http://localhost:3466/`.
5. Don't curl the Modal `/health` during a local run unless needed: it wakes Modal. Jobs carry a runner (SQL 044), so Modal won't take local jobs, but keep it quiet anyway.

## 1. Invites and data

- Invites: `python3 .claude/skills/guildops-walkthrough-qa/scripts/qa-invites.py --run rN` (default 3 operators, 2 approvers, 2 members). Every invite is single use: tell the tester to finish a role before logging out. Keep one operator invite for the supervisor's upload.
- Synthetic sheet: `python3 examples/ax-agent/workbooks/zeus_power.py --out var/qa/synthetic-zeus-power.xlsx` (equipment score = combat power).
- Upload (the built-in browser pane cannot pick files): `.claude/skills/guildops-walkthrough-qa/scripts/qa-upload.sh operator-rNc var/qa/synthetic-zeus-power.xlsx`. It prints the job id, status changes and per-node timings from `var/remote-run/job.log`. Re-uploading the same file gives `unchanged`; change a tab to get open items for the intake panel.

## 2. Tester session

Start one session with `model: claude-haiku-5-5`, `use_worktree: false` (it only reads and browses). Brief it as a first-time user, not a developer:

- Use the built-in browser at `http://localhost:3466`. Read the screen to decide where to click. Don't read source code first.
- Roles in order: operator → approver → member → operator again → approver again, using the named invites. Finish each role's steps before logging out.
- At every step, record: role, path, what was clicked, expected vs actual, timing, first-click behavior, and UX notes. Take screenshots into `var/qa/walkthrough/shots/NN-role-step.png`, numbered from a fresh range per run (e.g. 150+), plus 375px shots.
- Write a "N차 실행" section in `var/qa/walkthrough/notes.md` with a severity-ordered problem list. Add the job's timeline and node I/O summary (counts and statuses only, from `var/ax-pipeline/g-zeus/runs/<newest>/`) to `backend.md`.
- Same hard rules as above (g-zeus only, no invite URLs in notes, no code changes).

When a later run is needed, message the same tester session instead of starting a new one; it keeps context.

## 3. Findings → fix sessions

- Read the problem list and check each item in code before assigning (some are tool artefacts, e.g. "first click does nothing" in the pane).
- Group into sessions by files, so two sessions never touch the same files. Give each session:
  - the shots and notes it may read (nothing else under `var/`);
  - a **reserved migration number** (e.g. H1 046, H3 047, H2 048) — two sessions picking the same number broke a merge before;
  - done conditions as tests that fail the bad case, `npm test && npm run build`, 1440px + 375px screenshots, the AGENTS.md PR checklist;
  - "finish in one turn: commit, push, open a PR, don't merge".
- Product rules that are not adopted stay proposals: the session writes them in `wiki/findings.md` and the PR, and NEXT.md lists them under "min이 정할 것".

## 4. Merge and apply

For each PR, oldest dependency first:

1. CI green, and rerun the key suites yourself on the branch (`product/bin/ax-pipeline test`, `cd product/face && npm test && npm run build`).
2. Before merging two PRs with migrations, compare what they change: `grep -oiE "create or replace function guildops_v07\.[a-z_]+|alter table guildops_v07\.[a-z_]+"` on each. The same function in two files means the later one silently undoes the earlier.
3. If a PR conflicts in docs only, merge `origin/main` into it on a temp branch in a spare worktree (`git switch -C tmp-NN origin/<branch>`; `git merge origin/main`), then:
   - `git checkout --theirs -- wiki/sources/docs/generated` and `python3 check/docgen.py --write`;
   - `python3 scripts/resolve.py <conflicted md/py files>` (keeps both sides);
   - `python3 scripts/sortmig.py` (migration lists in `v07_apply.py` and `product/db/v07/README.md` in order);
   - `python3 scripts/renum.py` (gives fresh numbers only to requirement rows the branch newly added; edited rows keep theirs);
   - check `STATUS.md` for duplicated rows (`awk -F'|' '/^\| [^|]+ \|/{print $2}' STATUS.md | sort | uniq -d`) and merge them by hand;
   - run `check_pr_docs`, `relayout --check`, `check_v07_schema`, and the tests, then push `tmp-NN:<branch>`.
   Code conflicts: combine both sides by hand, then run the tests and build before pushing.
4. `gh pr merge N --merge`, then delete the remote branch (`git push origin --delete <branch>`; `gh --delete-branch` stops if the branch is checked out in a session worktree).
5. Remote SQL: `scripts/apply-sql.sh 047 048` (one transaction each, prints table/function/no-RLS counts). Order matters when migrations depend on each other.
6. Redeploy what changed: Modal `product/bin/guildops-modal deploy --no-model` (job server), Vercel preview `vercel deploy --yes` from the repo root (root dir `product/face`; `.vercelignore` keeps `var/` and secrets out). Restart the local run: stop its terminal tab (Ctrl-C, or close the tab you opened), wait for ports 3466/8790 to be free, start it again.

## 5. Report

- `scripts/shots-to-jpg.sh <report-dir> <first-number>` converts new shots.
- Keep one HTML report and republish it to the same artifact for each run (start from `assets/report-example.html`: facts row, verdict, a section per run with slideshow reels, the node mermaid and I/O table, a feature status table, the issue list, and a "fixed in PR" table). Charts and numbers: synthetic only, and say so.
- Show hand arithmetic for any money split the tester checked.

## 6. Close out

1. NEXT.md: remove finished items. STATUS, CHANGELOG, `wiki/status.md`, `wiki/versions.md` stay current. A session note goes under `goals/streams/`.
2. Archive the fix and tester sessions after their PRs merge (archive may need the call repeated with the label the app adds). Remove their worktrees once `git status --porcelain --untracked-files=no` is empty (drop a `var` symlink first so nothing outside is touched), then prune and delete local branches. Remote branches: only `main`.
3. Leave the local run up or stop it, and tell min which.
