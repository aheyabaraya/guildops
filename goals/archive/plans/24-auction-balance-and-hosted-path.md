> **보관(2026-12-02).** 이 플랜은 끝났다. **B(서버 연결·배포 경로)**는 #85–#106에서 했다: Modal 작업 서버(모델 켬, Anthropic API, 웹 함수 `serve`·작업 함수 `run_job`), 배포 대화 저장소, 미리보기에서 실제 시트로 총무 → 승인자 → 구성원 풀플로우(`goals/streams/QA-2026-12-02.md`). **A(경매 B11)**는 min이 2026-12-02 "B11 필수"로 정했고(D99) 이 플랜을 보관한 PR(SQL 062)이 했다: 전투력 우선 낙찰에도 잔액 검사(다음 전투력으로), 낙찰가는 낙찰자 길드 은행에서 빠짐(`auction_payment`), 취소는 되돌림. 아래 본문은 2026-11-30 인계 그대로다.

# 24 — Auction balance rule (B11) and the hosted path

Status: **handoff for the next PR (2026-11-30). Part A needs min's decision before code.** Draft PR branch `feat/balance-and-hosted-path`. This is where the next session starts.

After the 2026-11-30 final QA (six Haiku runs, PRs #47–#72, session note `goals/streams/QA-2026-11-30.md`), two things remain:

- **A.** The auction balance rule.
- **B.** The server connection: the hosted path Vercel → Modal → Supabase with a model.

Everything else from the QA is merged.

## Read first, in this order

1. `AGENTS.md`, then `NEXT.md` ("다음 손" and "min이 정할 것").
2. `goals/streams/QA-2026-11-30.md`: what was built and tested, and how.
3. For A:
   - `wiki/findings.md`, section "2026-11-30 G1 경매 마감이 …": the cause, options (a)–(c), and the priority-rule gap.
   - `goals/archive/plans/18-bids-draw-priority.md`: B1–B11, especially item 7 (B11) and the test list.
   - `product/db/v07/042_auction_close_reasons.sql`: the current `close_auction`, `auction_exclusions` and `no_payable`.
   - `product/face/lib/bids/rules.js`: the draw and priority mirror.
4. For B:
   - `wiki/decisions.md` D90 (Modal) and D92 (chat through the job server).
   - `ax-agent/jobserver/modal_app.py`, `ax-agent/jobserver/chat.py`.
   - `product/face/features/operator-chat/server/routes.js` and `engine/store.js` (the conversation store).
   - `product/bin/guildops-modal checklist`, `product/bin/guildops-wire-worker`.
5. Test procedure: `.claude/skills/guildops-walkthrough-qa/SKILL.md`.

## A. Auction balance rule (B11): min decides first

**What happens now.**
- B11 says the winning price comes out of the winner's guild bank balance. An ordinary award skips a winner whose balance is below the price and moves to the next bidder; if nobody can pay, the result is `no_payable` (042).
- A **priority** award (e.g. 스킬류 = 전투력 우선, at the start price) does not check B11 (plan 18 design).
- In QA run 6, a member with a bank balance of 62 won a 2000 start-price auction by priority.
- Until starting balances are in the ledger, the bank holds only reward shares, so ordinary auctions almost always end without a sale.

**Who is affected.** Members who want the item. Participants waiting for the sale proceeds. The operator, who can't tell whether the price is owed in-game or from the guild bank.

**Options** (findings G1):
- (a) Keep B11 as is. Auctions only make sense after starting balances are posted.
- (b) A guild policy turns the B11 check off, and payment happens in the game.
- (c) When nobody can pay, mark the result "보류" instead of no sale, and the operator picks the next rank.
- Plus a separate choice: apply B11 to priority awards too, with the next rank being the next combat power.

**Ask min:**
1. Is the auction price paid from the guild bank (B11) or in the game?
2. Which of (a)/(b)/(c)?
3. Do priority awards check the balance?

Record the answer in `wiki/decisions.md` (the next D number) before coding.

**Then implement** (new migration after the latest number, guild-scoped):
- `close_auction` follows the decision for both ordinary and priority awards. The result reason states it (extend the 042 reasons).
- The ledger entry for the price matches the decision: deduct from the bank, or record "paid in game" with no bank entry.
- The close card says plainly whether and where the price was paid.
- Tests that fail the bad case:
  - a priority winner below the balance is awarded when the rule says to check;
  - a bank deduction is made when the policy says in-game;
  - a remainder or price lands on the wrong member.
- QA with the skill: the operator opens a 스킬류 auction, two members bid (one with combat power and a low balance), the operator closes it, and the result matches the rule.

## B. Server connection (hosted path)

Already done: Modal app `guildops-ax-agent` is deployed with the model off (`https://aheayabaraya--guildops-ax-agent-serve.us-east.modal.run`, scale to zero, runner `modal`). The secret holds the job token and worker DB DSN. Vercel preview has `GUILDOPS_DATABASE_URL`, `GUILDOPS_JOB_URL` and `GUILDOPS_JOB_TOKEN`. Remote SQL is applied through 046.

Order:
1. **min: Anthropic API key.** min runs `product/bin/guildops-wire-worker` in their own terminal (hidden key prompt). This rotates the token and DSN in Modal, Vercel and the local file together. Then the supervisor runs `product/bin/guildops-modal deploy` (model on) and redeploys the Vercel preview. Never handle the key value yourself.
2. **Deployed chat store (code).** Today the face keeps conversations in a local file store, which can't work on Vercel. D92 says the job server's Volume holds the masked conversation. Add job-server endpoints for listing, reading and appending conversations, guild-scoped and token-protected, and make the face use them when `GUILDOPS_JOB_URL` is set. Masked text only. Tests: another guild's conversation is not readable, unmasked text is refused, and it works with the job server asleep (cold start shows "켜는 중").
3. **Hosted walk.** Run the walkthrough skill against the Vercel preview: min signs in to Vercel in the browser pane, and synthetic `g-zeus` only. Check:
   - upload → Modal claims (runner `modal`) → analysis with the model → panel;
   - the chat answers through Modal;
   - the screenshot read (remove `GUILDOPS_SCREENSHOT_BACKEND=off` from Vercel once the key exists);
   - "처리 중…" under real network latency.
4. **Hosted checks found in QA:**
   - the Modal URL shows region `us-east` while the config says `ap-southeast` (confirm the region name in Modal docs);
   - the container stays alive while a wake request drains the queue;
   - the stale-job requeue after a container stop.

## Out of scope

Real guild data (min's own local QA, NEXT "다음 손"), Discord, new features.

## Done when

- A: decision recorded, rule implemented with failing-case tests, a QA run on `g-zeus` showing the rule on screen, and the remote SQL applied.
- B: the model runs on Modal; chat and analysis work on the Vercel preview with a deployed conversation store; one hosted walkthrough run is recorded in the report; NEXT, STATUS and the session note are updated.
