# R03 — Merge test for PR #13 (no push, no real merge)

**Status: open.** Runner: Grok 4.6. Test only. You work in a throwaway worktree created from `origin/main`. Do not push, do not open/close/merge PRs, do not touch remote branches, do not apply SQL, do not deploy.

## Goal

Find every problem that merging PR #13 (`feat/v07-functions` → `main`) would cause, before min merges it.

## Steps

1. `git fetch origin` then confirm you are on a detached `origin/main` worktree (`git status`, `git log -1`).
2. `git merge --no-ff --no-commit origin/feat/v07-functions`. Record: conflicts (file list), auto-merged files, whether it is a fast-forward-able ancestry (`git merge-base --is-ancestor origin/main origin/feat/v07-functions`).
3. If conflicts exist: list each hunk and which side should win and why. **Do not resolve by guessing**; write it in the report. Then `git merge --abort` and stop step 4 for the conflicting state, but still run step 4 on the branch tip alone (`git checkout --detach origin/feat/v07-functions`) so test failures are known.
4. On the merged (or branch-tip) tree run and record exact output summaries:
   ```sh
   cd face && npm ci && node --test lib/ && npx next build && cd ..
   python3 -m unittest discover -s service -p "test_*.py"
   python3 -m unittest discover -s check -p "test_*.py"
   python3 -m unittest discover -s ax-agent -p "test_*.py"
   python3 -m unittest discover -s adapters -p "test_*.py"
   python3 check/check_pr_docs.py
   python3 check/check_mapping_proposal.py
   python3 check/check_v07_schema.py
   ```
   Live tests are skipped without `GUILDOPS_V07_LIVE` — that is expected; note it.
5. Static merge hazards to check and report:
   - files that exist on both sides with different intent (e.g. two copies of a helper, duplicated CSS selectors, duplicated `AREAS` keys, duplicated SQL file numbers in `product/db/v07/`);
   - `product/service/v07_apply.py` file list vs files present in `product/db/v07/` (missing, extra, out of order);
   - `VERSION` vs contract JSON vs `STATUS.md`/`wiki/versions.md` (the PR changed a lot of code but `VERSION` is still `0.2.8` — report whether `AGENTS.md` requires a bump);
   - stray files that should not be merged (`package-lock.json` at repo root, `.vercel/`, `product/db/supabase/.temp`, anything under `var/`, any `.xlsx`/`.png` with real data);
   - `.gitignore`/`.vercelignore` gaps.
6. Clean up: `git merge --abort` if still merging; leave the worktree as is.

## Never

Read `var/`, real workbooks, screenshots, `.env*`, tokens, `product/db/supabase/.temp`. No commits to any branch that exists on the remote.

## Output

Write `goals/reports/R03-merge-test-pr13.md` (create the folder) with: merge result, conflict table, test table (command → pass/fail counts → first failing test name and message), hazard list with severity (blocker / should-fix / note), and a one-paragraph verdict "safe to merge as is / merge after fixing X". Final message: the verdict and the blocker list.
