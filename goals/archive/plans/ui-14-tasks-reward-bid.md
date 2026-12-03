# UI-14 (W2-F) · 할 일 한 목록 + 보상 등록 한 단계씩 + 입찰 화면 정리

상태: 완료(2026-12-03, 세션 W2-F, Grok 3회: 구현 → 브라우저 일곱 가지 → 하이드레이션 전 고르기). 병합 전. 채택: D110(UI/UX 최종 정비, min 2026-12-03). 구현은 Grok(D60), 검증·문서·커밋은 Claude.
근거: `goals/ui-ux-redesign-2026-12-03.md` §2.1, §3.8, §3.9, §3.11, §5(P1-2, P1-5). 보는 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`(함수 `todos()`, `vTodo()`, `vRaid()`, 입찰 시트 `bid`).

**읽지 않는다: `var/`, `*.xlsx`, `*.xls`, 스크린샷, `.env*`, 토큰·인증서, `product/db/supabase/.temp`, `~/Downloads`.** 실제 캐릭터 이름·금액을 코드·테스트·문서에 넣지 않는다. 테스트 값은 `synthetic-*`, `c-alpha` 같은 합성 값만 쓴다.

## 목표

1. **할 일(P1-2)**: 총무·승인자의 할 일을 **한 카드 목록**으로. 처리함(출금 요청·아이템 전달·마감할 경매) + 반영 대기(승인 카드·사후 확인·시작 잔액) + 시트 명단 후보 + 총무 자기 초안의 승인 대기. 빈 묶음은 그리지 않는다. 전부 비면 한 줄 `할 일이 없어요`.
   - **승인 카드**(승인자): 무엇·언제·누가 만들었는지, 얼마를 몇 명에게 어떻게, 사람별 몫, 버튼 둘 「은행에 반영해요」 / 「돌려보내요」.
   - **작성자 문장**: 초안을 만든 사람이 보면 버튼 자리에 `직접 만든 초안은 다른 승인자가 반영해요`(D16). **초안이 있을 때만** 나온다(초안이 0건이면 이 문장도, 옛 `초안을 만든 사람은 승인할 수 없어요` 머리 문장도 없다).
   - 구성원은 할 일을 보지 못한다(지금처럼 `resolveView`가 내 현황으로 보낸다. 컴포넌트도 구성원이면 아무것도 그리지 않는다).
2. **보상 등록(P1-5)**: 「사진으로」/「직접 적기」 중 **고른 하나만 열린다**(다른 쪽은 `hidden`). 네 단계는 한 번에 하나: 결과(4단계) 화면에서는 고르기·직접 적기 폼을 그리지 않는다. 2단계(정리 결과)에서 **확인이 필요한 줄만** 강조한다(모르는 이름 = 황토 테두리 + 점선 칩 `누구인지 몰라요`, D93: 새 캐릭터를 만들지 않음). 확실한 줄은 강조하지 않는다.
3. **입찰 화면 잔여(운영 2026-12-03에서 본 것)**:
   - 페이지 머리의 빈 「입찰 방법」 접힘(`#bid-howto`)을 없앤다. 규칙 네 줄은 **열린 경매 카드 안** 「규칙」 접힘으로 옮긴다(`data-bid-rules`).
   - 「직접 아이템 적기」 줄(`#auction-open-manual` details)과 늘 열린 「입찰을 열어요」 폼을 입찰 목록에서 뺀다. 경매 열기는 「＋ 기록하기 › 입찰 열기」(총무)에서만: 그 링크는 `area=bid&tab=open`이고, 그 화면에 `#listed-items`(올라온 아이템)과 `#auction-open` 폼이 접힘 없이 나온다.
   - 입찰 목록은 **열린 경매 먼저, 그다음 마감 결과**. 마감 결과가 5개를 넘으면 처음 5개 + 카드 아래 「더 보기 (n)」/「접기」.
   - 총무가 입찰 목록에 있을 때 경매를 기다리는 아이템이 있으면 한 줄 `경매를 기다리는 아이템 n개` + 「입찰 열기」 링크(`#listed-hint`)만 둔다. 구성원·승인자에게는 없다.
4. **데스크톱 배치**: 같은 줄 카드는 위·아래 경계가 같다(grid `align-items: stretch`, 카드 `display:flex; flex-direction:column`, 「더 보기」는 `margin-top:auto`로 카드 바닥). 5줄 넘는 목록은 「더 보기 (n)」/「접기」 — `features/home/Home.module.css`의 `.more`·`.moreOpen`·`.moreClose`·`.foot` 규칙과 같은 동작(복사해서 새 공용 컴포넌트로, 아래). 761px 미만은 한 열, 375px에서 본문 가로 스크롤 없음(D63).

## 건드릴 파일 (이것만)

- `product/face/features/tasks/view.js` — 다시 쓴다. `TasksArea`(async: 세션·inbox·후보·줄 읽기) + 순수 `TodoList`(테스트 대상). `PostConfirm`은 없앤다(목록에 흡수).
- `product/face/features/tasks/todo-items.js`(새, 순수) — inbox·pendingRuns·candidates·runLines·roster → 묶음 배열. 금액은 **받은 값 그대로** 쓴다(계산하지 않는다. `각 7,500`은 credit 줄 금액이 모두 같을 때 그 값을 그대로 보여 줄 뿐).
- `product/face/features/tasks/Tasks.module.css`(새) — 토큰 이름만(`--surface`, `--line`, `--wait`, `--wait-bg`, `--space-*`, `--r-card`, `--pad-card`, `--gap-card`, `--touch` 등, `goals/ui-ux-redesign-2026-12-03.md` §4.5). 색 값을 새로 적지 않는다.
- `product/face/features/tasks/todo.test.mjs`(새)
- `product/face/features/staff/view.js` — `ApproveArea`·`ApproveEvidence` 제거(할 일로 이동). `RaidArea`: 고르기를 새 클라이언트 컴포넌트로, 결과 단계에서 고르기·직접 적기 숨김, 중복 `id="draft-note"` 없애기, 「몫은 시스템이…/은행에 넣지 않아요」 문장은 마지막 버튼 아래 한 줄 `은행 반영은 승인자가 해요`로.
- `product/face/features/staff/client/RewardEntry.js`(새, `"use client"`) — 고르기 상태. 사진 패널과 직접 적기 패널을 children/props로 받아 고르지 않은 쪽에 `hidden`. 기존 라디오(`name="reward_entry"`, `value="photo|manual"`)와 클래스(`reward-entry-choice`, `reward-entry-option`, `reward-entry-title`, `reward-entry-hint`, `reward-entry-photo`, `reward-entry-manual`)는 유지(전역 CSS가 쓴다). 라디오는 제어 컴포넌트.
- `product/face/features/staff/client/RaidWizard.js` — 2단계 줄 강조(`data-unsure="true"` + 모듈 CSS 클래스), 칩 문구 `누구인지 몰라요`, 2단계 위 한 줄 `읽은 참석자 n명 · 확인할 줄 m개`(m=모르는 이름 줄 수). 3단계 제출 버튼 아래 `은행 반영은 승인자가 해요`.
- `product/face/features/staff/Staff.module.css`(새) — 확인 줄 강조(`border: 1px solid var(--wait)`, `background: var(--wait-bg)`), 점선 칩(`border: 1px dashed var(--wait)`).
- `product/face/features/staff/reward-entry.test.mjs`(새)
- `product/face/features/bid/view.js`, `product/face/components/BidArea.module.css` — 위 3·4.
- `product/face/features/bid/open-page.test.mjs`(새)
- `product/face/components/ui/MoreRows.js`, `product/face/components/ui/MoreRows.module.css`(새, 공용) — `<MoreRows rest={[...]} label="...">children</MoreRows>`: rest가 비면 null, 아니면 `<details data-more>` + summary `더 보기 (n)`/`접기`. CSS는 Home.module.css `.more` 규칙 복사.
- `product/face/features/shell/view.js` — 배선만: `area==="tasks"`와 `area==="approve"` 둘 다 `<RecordMenu …id="record-top">`(총무만 그려짐) + `<TasksArea guild role state live extras />`. `ApproveArea`/`PostConfirm` import 제거. 다른 줄은 건드리지 않는다.
- `product/face/lib/query.js` — `RECORD_ENTRIES`의 입찰 항목에 탭 `open`을 붙인다(예: `["bid", "입찰 열기", "open"]`). `resolveView`: `area==="bid"`이고 `role==="operator"`이고 `tab==="open"`이면 `tab="open"` 유지, 그 밖의 bid는 `tab=""`. 다른 영역 규칙은 바꾸지 않는다. `recordEntriesFor`가 세 번째 값을 돌려주는지 확인.
- `product/face/features/shell/AreaNav.js` — `RecordMenu`가 항목의 세 번째 값(탭)을 `faceHref`에 넣는다. 그 밖은 그대로.
- `product/face/lib/data/postgres.js`, `product/face/lib/data/fixture.js` — 새 읽기 `runLinesRead({ guildId, userId, runIds })` → `[{ runId, lines: [{ characterId, amount, kind }] }]`. Postgres: `asUser(userId, …)`로 `guildops_v07.settlement_lines`를 `guildops_v07.settlement_runs`(같은 `guild_id = guildops_v07.guild_uuid(guildId)`, `status in ('draft','approved')`)와 이어 `run_id = any(ids::uuid[])`만 읽는다(splitPreviewRead와 같은 방식, **새 SQL 파일·함수 없음**). 픽스처: 호출자가 그 길드의 operator/approver가 아니면 `[]`; 같은 길드 `draft|approved` 런의 `lines`를 복사해서 돌려준다.
- 테스트 갱신(아래 「바꿔도 되는 기존 테스트」만).

## 하면 안 되는 것

- `product/face/app/globals.css`, `app/layout.js` 수정 금지(토큰만 쓴다). `features/bank/*`, `features/guild/*`, `components/SourceTabs*`, `features/shell/BoundSheets.js`, `components/IntakeScreen*`, `features/intake/*`, `components/ui/EmptyState.js`, `components/ui/StepIndicator.js`, `features/shell/ShowcaseBanner.js`, `product/service/showcase_seed.py`, `features/home/*` 수정 금지(다른 세션 파일).
- SQL(`product/db/**`), 계약, 원장·금액 계산, 권한 규칙, 라우트(`app/g/[guild]/*/route.js`) 수정 금지. 승인은 지금처럼 `POST /g/[guild]/approve`(run_id 하나), 돌려보내기는 `POST /g/[guild]/reject`(run_id, reason 필수). D16(작성자 ≠ 승인자)은 서버가 계속 거절한다.
- 일괄 버튼(`모두 승인`, `한번에`)을 만들지 않는다. 승인 카드마다 자기 run_id 폼 하나.
- `features/shell/todo-count.js`(배지 수) 규칙은 바꾸지 않는다.
- 문서(`wiki/`, `STATUS.md`, `NEXT.md`, `CHANGELOG.md`, `wiki/sources/docs/generated/`)는 손대지 않는다(Claude가 한다). 커밋·푸시하지 않는다.
- 화면 위 설명 문장을 새로 넣지 않는다. 해요체(D35). 기술 단어(uuid, run id, 상태 코드)를 화면에 쓰지 않는다.

## 할 일 상세

`TodoList({ guild, role, state, inbox, pendingRuns, candidates, runLines, roster })` → `<section id="tasks-area" className=…>` (구성원이면 `null`).

묶음(순서, 비면 그리지 않음). 각 묶음은 카드 하나: `<section className={css.group} data-todo-group="<key>">` + `<h2>` 묶음 이름 + 개수, 그 안 `<ul>` 카드 줄. 6줄 이상이면 5줄 + `MoreRows`.

승인자:
1. `approve` — 이름 `승인할 초안`. **이 묶음 section의 id는 `approve-desk`**, 그 안 `<ul id="approve-list">`. pendingRuns 중 `status !== "approved"`인 초안 전부(남이 만든 것·내가 만든 것·명단 확정 전 포함). 카드 `<li data-todo-kind="approval" data-run="<runId>">`:
   - 첫 줄(작게): `날짜 · 총무가 만듦` (createdByMe면 `날짜 · 내가 만든 초안`). 날짜가 없으면 날짜 생략.
   - 제목 `<h3>`: `${boss || "이름 없는 기록"} 보상`.
   - 금액 줄(`data-approve-summary`): `${formatNumber(total)} → ${n}명` + (credit 금액이 모두 같으면 ` 각 ${formatNumber(그 금액)}`) + ` · ${basisLabel || method 라벨}` + ` · 길드 잔여 ${formatNumber(remainder)}`. n = 그 런의 credit 줄 수. 줄 정보가 없으면(읽기 실패) `→ n명`·사람별 부분을 빼고 합계·방식·잔여만.
   - 사람별(`<ul data-approve-people>`): credit 줄마다 `<li>이름 금액</li>`(이름은 roster에서 characterId로, 없으면 `확인 전 캐릭터`), 금액 `formatNumber`.
   - 행동 자리(`data-approve-actions`):
     - `rosterStatus === "draft"` → `<p id="approve-roster-draft">명단 확정 전이라 아직 반영할 수 없어요</p>` (id는 첫 번째 것에만 붙여도 됨), 버튼 없음.
     - createdByMe → `<p id="approve-own-draft">직접 만든 초안은 다른 승인자가 반영해요</p>`, 버튼 없음.
     - 그 밖 → `<form method="post" action="/g/${guild}/approve" className="approve-apply-form">` hidden `role=approver`, `actor`(지금처럼 `ACTOR.approver`), `run_id` + `PrimaryButton` 「은행에 반영해요」; 그 옆 `<details className=… data-reject>` summary 「돌려보내요」(버튼 모양), 안에 `<form method="post" action="/g/${guild}/reject" data-refusal-form id="reject-draft-form"(첫 번째만)>` hidden `role=approver`, `actor`, `run_id` + `<input name="reason" required maxLength=200 aria-label="돌려보내는 이유" placeholder="돌려보내는 이유">` + 제출 「돌려보내요」.
2. `confirm` — `사후 확인`: inbox.withdrawals_unconfirmed(`출금 · 이름 · 금액`) + deliveries_done 중 `!confirmed`(`전달 · 아이템 → 낙찰자`). 처리한 사람이면 `처리한 사람은 확인할 수 없어요`, 아니면 기존 확인 폼(`/withdrawals` action=confirm, `/deliveries` action=confirm) 「확인했어요」.
3. `opening` — `시작 잔액`: inbox.opening_batches. 기존 승인/거절 폼(`/opening`) 그대로, 만든 사람이면 `만든 사람은 승인할 수 없어요`.

총무:
1. `withdrawals` — `출금 요청`: withdrawals_open. 카드 `<b>이름 → 받는 캐릭터</b>` · 금액 · `게임 안에서 준 뒤 눌러요`(줄 아래 메타 한 줄) · 기존 처리 폼 버튼 「줬어요」 + 기존 거절 접힘(이유 필수).
2. `deliveries` — `아이템 전달`: deliveries_open(`아이템 → 낙찰자`, 기존 `/deliveries` action=done 폼, 버튼 「전달했어요」) + deliveries_done 중 `!confirmed`(배지 `전달함 · 확인 전`, 기존 되돌리기 폼).
3. `auctions` — `마감할 경매`: auctions_to_close, 링크 「마감하러 가기」 → `faceHref(guild,{role,area:"bid",period})`.
4. `candidates` — `명단 후보`: 시트 후보가 있으면 카드 하나 `시트에서 온 명단 후보 n명` · `확인하면 캐릭터가 생겨요` · 링크 「확인하기」 → `faceHref(guild,{role,area:"guild",tab:"roster",period})`.
5. `waiting` — `승인 대기`(id `todo-waiting`): 총무가 볼 수 있는 pendingRuns 중 `status !== "approved"` 초안. 승인 카드와 같은 머리·금액·사람별 줄, 행동 자리는: 명단 확정 전이면 링크 「명단 확정하러 가기」(`faceHref(guild,{role,area:"guild",tab:"raids",period})`), createdByMe면 `직접 만든 초안은 다른 승인자가 반영해요`, 아니면 `승인자가 반영해요`. 버튼 없음. **이 묶음에 `approve-desk` id를 쓰지 않는다.**

전부 비면: `<p id="todo-empty">할 일이 없어요</p>`(총무 「＋ 기록하기」는 이미 shell이 위에 둔다).

`TasksArea({ guild, role, state, live, extras })`: live면 지금처럼 빈 상태 한 줄. 아니면 `resolveGuildAccess`로 세션 → `operatorInbox`(실패하면 null, 그래도 pendingRuns 묶음은 그린다), 총무면 `sheetCandidates`, `extras.pendingRuns`의 초안 run id로 `runLinesRead`(없거나 실패하면 빈 줄), roster는 `extras.roster`. 그다음 `TodoList`.

배치(Tasks.module.css): `.groups { display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: var(--gap-card); align-items: stretch }`, 761px 미만 한 열. `.group { display:flex; flex-direction:column; background:var(--surface); border-radius:var(--r-card); box-shadow:var(--shadow); padding:var(--pad-card); min-width:0 }`. 승인 묶음은 넓게(`grid-column: 1 / -1`). 카드 줄 사이 구분선 `var(--line)`. 버튼 높이 `var(--touch)` 이상. 이름은 말줄임 없이 줄바꿈.

## 입찰 상세

- `BidView`: `const opening = role === "operator" && state.tab === "open"`.
  - `opening`이면: `PageHeader title="입찰 열기"`, `#listed-items`(지금 마크업 그대로, 있을 때만), `<form id="auction-open" …>`(지금 필드 그대로, **details로 감싸지 않음**, h2 「입찰을 열어요」 유지), 그 아래 링크 「입찰 목록 보기」 → `faceHref(guild,{role,area:"bid",period})`. 경매 카드 목록은 그리지 않는다.
  - 아니면: `PageHeader title="입찰"`(children 없음). 총무이고 `pending.length`면 `<p id="listed-hint">경매를 기다리는 아이템 ${n}개 <a href=…tab=open>입찰 열기</a></p>`. 그다음 `<section data-bid-group="open">`(열린 경매가 있을 때만, h2 `열린 입찰`) 카드들, `<section data-bid-group="closed">`(마감이 있을 때만, h2 `마감된 경매`) 카드들 — 마감 6개 이상이면 5개 + `MoreRows`. 열린 경매도 마감 경매도 없으면 `<p className="sub">열린 입찰이 아직 없어요.</p>`.
  - 열린 카드 안(입찰 폼 아래): `<details className={styles.fold} data-bid-rules id={"bid-rules-" + auction.id}><summary>규칙</summary>` + `HOWTO_LINES` 네 줄 `</details>`.
  - 카드 목록 배치: 데스크톱(761px 이상) 두 열 grid, `align-items: stretch`, 카드 flex column, 카드 바닥 줄(마감·연장, ⋯)은 `margin-top:auto`. 375px 한 열.
- 나머지(추첨 접힘, 결과 한 문장, ⋯ 정정 메뉴, BidLive, 사진 붙이기)는 그대로.

## 보상 등록 상세

- `RaidArea`: `PageHeader title="보상 등록"`(설명 없음).
  - `isResult`(결과 단계)면: StepIndicator current=3, 계산 결과, `draft-note` 하나, 경매 실패 줄, `RosterNext`, 링크 「새 보상 등록」(`faceHref(guild,{role,area:"raid",period})`). **`#reward-entry`·`#tonight-manual`·`RaidWizard`는 그리지 않는다.**
  - 아니면 `<RewardEntry initial={readDisabled ? "manual" : "photo"} photo={<RaidWizard …/>} manual={<직접 적기 섹션/>} />`. 직접 적기 섹션은 지금 `#tonight-manual > #tonight > form`(필드·이름·`once` 그대로) — 그 안의 `SplitPreviewBlock`/`draft-note` 중복은 없애고 제출 버튼 아래 `<p className="dim">은행 반영은 승인자가 해요</p>`.
  - RewardEntry 마크업: `<div id="reward-entry" className="reward-entry">` + `<fieldset className="reward-entry-choice"><legend>무엇으로 기록해요?</legend>` 라디오 둘(`사진으로`/`직접 적기`, 힌트 문구 지금 것) + `<div className="reward-entry-photo" id="reward-entry-photo" hidden={mode!=="photo"}>` + `<div className="reward-entry-manual-wrap" hidden={mode!=="manual"}>`(안에 manual).
- `RaidWizard` 2단계: 참여자 줄 `className={row.unknown ? \`raid-wizard-row ${css.unsure}\` : "raid-wizard-row"}`, `data-unsure={row.unknown ? "true" : undefined}`, 칩 `<span className={\`unknown-chip ${css.unknownChip}\`}>누구인지 몰라요</span>`(모르는 줄에만). 목록 위 `<p data-read-summary>읽은 참석자 ${participants.length}명 · 확인할 줄 ${unknown 수}개</p>`(참석자가 0이면 그리지 않음). select 첫 option 문구 `누구인지 몰라요`.

## 완료조건 (나쁜 경우를 실패시키는 테스트)

모두 출시 진입점을 부른다(컴포넌트는 `renderToStaticMarkup`, 서버는 `product/service` 테스트가 띄우는 면). 기대값을 테스트 안에서 다시 계산하지 않는다. JSX 로더는 기존 테스트처럼 `register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url)`(경로는 파일 위치에 맞게).

`product/face/features/tasks/todo.test.mjs`:
- `operator to-do puts withdrawals, deliveries, candidates and waiting drafts in one list` — 합성 inbox(출금 1, 전달 1, 마감 0) + 후보 2 + 내 초안 1 → `#tasks-area` 안 묶음 `withdrawals`, `deliveries`, `candidates`, `waiting`이 한 section에 있고 `auctions` 묶음과 `approve-desk`는 없다.
- `empty groups are not drawn and an empty list says 할 일이 없어요` — 빈 inbox·빈 runs → `data-todo-group` 0개, `할 일이 없어요` 하나, `기다리는 출금 요청이 없어요`·`미확인 0건`·`전달할 아이템이 없어요` 없음.
- `approval card shows author, total, per-person split and two buttons` — 승인자, 남이 만든 초안(합계 30000, credit 7500×4, remainder 0, 이름 synthetic-alpha…) → `총무가 만듦`, `30,000 → 4명 각 7,500`, `길드 잔여 0`, 네 이름과 `7,500`, `은행에 반영해요`, `돌려보내요`, `name="run_id"`, `action="/g/g-test/reject"`, `required`.
- `author sees the D16 sentence instead of buttons, and only when a draft exists` — createdByMe 초안 → `직접 만든 초안은 다른 승인자가 반영해요`, `은행에 반영해요` 없음; 초안 0건 → 그 문장도 `초안을 만든 사람은 승인할 수 없어요`도 없음.
- `roster draft has no approve button` — rosterStatus draft → `명단 확정 전이라 아직 반영할 수 없어요`, approve 폼 없음.
- `member gets no to-do markup` — role member → 빈 문자열.
- `long groups fold after five rows` — 출금 7건 → 보이는 줄 5 + `더 보기 (2)`·`접기`.
- `runLinesRead returns lines for staff only` — `createFixtureStore()`의 g-zeus `run-seed-draft`: 승인자 userId로 줄 3개(credit 2), 구성원 userId로 `[]`. (픽스처의 사용자 id는 `lib/fixture.js`의 `ACTOR`·멤버십을 보고 고른다.)

`product/face/features/staff/reward-entry.test.mjs`:
- `reward entry opens one way at a time` — `RaidArea`(ui-polish.test.mjs처럼 호출) → `reward-entry-photo`와 `reward-entry-manual-wrap` 중 정확히 하나만 `hidden`이 없다; 기본은 사진.
- `read disabled opens the manual form` — `screenshotBackend()`가 off가 되는 조건(환경 변수, `lib/screenshot/limits.js`를 읽고 맞춘다)에서 manual 쪽만 열림.
- `result step draws only the result` — `extras.notice="draft-preview"` → `id="reward-entry"`, `id="tonight"`, `id="raid-wizard"` 없음, `새 보상 등록` 있음, `id="draft-note"`는 1번.
- `wizard marks only rows that need a check` — `RaidWizard`를 직접 렌더할 수 없으면(1단계 시작) `lib/raid-wizard.js`가 아닌 컴포넌트 쪽 순수 도우미를 하나 내보내(`participantRowProps(row)` 같은) 그것을 테스트: unknown → `data-unsure="true"`와 `누구인지 몰라요`, known → 둘 다 없음.

`product/face/features/bid/open-page.test.mjs`:
- `bid list has no empty howto heading and no open form` — 총무·구성원 `BidView`(state.tab "") → `id="bid-howto"`, `입찰 방법`, `직접 아이템 적기`, `id="auction-open"`, `id="auction-open-manual"` 없음.
- `record menu 입찰 열기 reaches the opening form` — `recordEntriesFor("operator")`의 입찰 항목이 탭 `open`을 갖고, `resolveView({area:"bid",tab:"open"},"operator").tab === "open"`, member·approver는 `""`; 총무 `BidView`(state.tab "open") → `id="auction-open"` 있고 그 폼이 `<details` 안이 아니다(폼 앞에 열린 details가 없음), `입찰을 열어요` 있음, 경매 카드(`data-bid-state`) 없음.
- `member with tab open still sees the list` — role member, state.tab "open" → `auction-open` 없음.
- `open auctions come before closed results` — 마감 1 + 열림 1(배열 순서 마감 먼저) → 마크업에서 열린 카드가 먼저.
- `rules sit inside each open card` — 열린 카드 안에 `data-bid-rules`와 `마감 전에는 남의 입찰이 안 보여요`, 마감 카드 안에는 없음.
- `closed results fold after five` — 마감 7개 → `더 보기 (2)`.
- `listed hint for the operator only` — 올라온 아이템이 있을 때 총무 목록 화면에 `id="listed-hint"`·`tab=open` 링크, 구성원에는 없음.

서버 규칙(그대로여야 함): 기존 `product/service/test_next_face.py`의 `test_approver_desk_and_creator_cannot_approve`·`test_ui_approval_creator_forbidden`에서 POST 거절 단언(`초안을 만든 사람은 승인할 수 없어요`, `상태는 초안이에요`, 구성원 403)은 **그대로 둔다**. 기존 node 테스트 중 `approver_must_differ`를 보는 것(`lib/ratio/approve.test.mjs`, `lib/reward-roster-flow.test.mjs` 등)은 고치지 않고 통과해야 한다.

## 바꿔도 되는 기존 테스트 (이 변경 때문에 실패할 때만, 단언을 약하게 하지 말고 새 모양으로)

- `product/service/test_next_face.py`: 할 일·승인·보상 등록·입찰 화면 함수만 — `test_approver_desk_and_creator_cannot_approve`, `test_ui_approval_creator_forbidden`(페이지 단언: `approve-evidence`/`승인 근거`/`상태 초안`/`한 건만 반영해요`/머리 문장 → 새 카드 단언으로. approve 폼 수 = 남이 만든 확정 초안 수, `모두 승인`·`한번에` 없음은 유지), `test_ui_raid_*`, 할 일 배지·경로 테스트(1680행 근처). 다른 함수는 건드리지 않는다(W2-K가 이 파일을 고치는 중).
- `product/service/test_face_bids.py`: `bid-howto`·`auction-open`·`auction-open-manual`·`listed-items`를 `area=bid`에서 찾는 함수 → 총무는 `area=bid&tab=open`에서, 규칙은 열린 카드의 `data-bid-rules`에서. 구성원·승인자에게 열기 폼이 없다는 단언은 유지.
- `product/face/lib/unclear-texts.test.mjs`(ApproveArea import) → `TodoList`로.
- `product/face/lib/ui-polish.test.mjs`, `product/face/features/bid/p0-5.test.mjs` — 바뀐 마크업 때문에 실패하는 단언만.

## 검증 명령 (Grok이 돌리고 결과를 적는다)

```
cd product/face && npm test
cd product/face && npm run build
python3 -m unittest product.service.test_next_face product.service.test_face_bids
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
python3 check/relayout.py --check
```

`npm run build`가 남긴 `.next/`는 지우지 않아도 된다. 다른 큰 임시 파일을 만들지 않는다.

## 검증 뒤 고칠 것 (Claude 브라우저 확인, 2026-12-03, 1차 결과 위에서)

1차 구현은 테스트를 통과했고 대부분 맞다. 아래만 고친다. 다른 곳은 건드리지 않는다. 위 「하면 안 되는 것」은 그대로다.

1. **할 일 제목.** `#tasks-area` 맨 위에 `PageHeader title="할 일"`(설명 없음)을 둔다(총무·승인자 모두). 지금은 제목이 없어 375px 승인자 화면에서 첫 카드가 위 막대에 붙는다. 테스트: `todo.test.mjs`에 「할 일」 h1이 하나 있는지.
2. **시작 잔액 줄.** 지금 `시트 · 1명150`처럼 금액이 붙어 나온다. `시트 · 1명 · 150`(금액은 `formatNumber`)로. 테스트: 합성 opening batch(lines 1, total 150) → `1명 · 150`.
3. **승인 카드 사람별 줄 폭.** 데스크톱에서 승인 묶음이 한 줄 전체라 이름과 금액이 화면 양 끝으로 벌어진다. `data-approve-people` 목록에 `max-width: 360px`(모듈 CSS).
4. **입찰 접기 표시.** `components/BidArea.module.css`의 `.fold > summary`(규칙·마감·연장·입찰 내역·추첨 검증)가 펼침 표시 없이 굵은 글자만 보여 빈 제목처럼 읽힌다(운영에서 min이 지적한 것과 같은 모양). summary 뒤에 `::after { content: "›" }`를 두고 `[open]`이면 90도 돌린다. summary 글자는 `font-weight: var(--fw-regular)`, 색 `var(--text-2)`(추첨 검증 summary 안의 해시·검사 결과 배치는 그대로). 터치 높이 44px 유지. 기존 `p0-5.test.mjs`의 375px 단언이 깨지지 않게.
5. **결과 단계 같은 문장 반복.** 결과 화면에 「계산됨 · 승인 전」이 네 번 나온다(껍질 알림, EvidencePanel 출처 줄, `SplitPreviewBlock` 안 `<p>계산됨 · 승인 전</p>`, `#draft-note`). `SplitPreviewBlock` 안의 `<p>계산됨 · 승인 전</p>`를 지우고, 계산된 초안일 때 `#draft-note` 글은 `은행 반영은 승인자가 해요`(id 유지, 한 번). 초안이 없을 때 문장은 그대로. 테스트: `reward-entry.test.mjs` 결과 단계에서 `#raid-area` 안 「계산됨 · 승인 전」이 1번 이하, `은행 반영은 승인자가 해요` 1번.
6. **직접 적기 안내 줄 자리.** `은행 반영은 승인자가 해요`가 참석자 목록 아래, 카드 왼쪽 끝에 여백 없이 붙어 있다. 제출 버튼이 든 `.actionbar` 바로 다음으로 옮기고, 폼 칸과 같은 좌우 여백(모듈 CSS 클래스, 토큰만).
7. **카드 아래 빈 자리.** 375px 총무 「승인 대기」 카드에서 「직접 만든 초안은 다른 승인자가 반영해요」 아래에 빈 자리가 크다. `Tasks.module.css`에서 행동 자리 안 `p`의 `margin: 0`.

검증 명령은 위와 같다(`npm test`, `npm run build`, `python3 -m unittest product.service.test_next_face product.service.test_face_bids` — 지금 main과 같은 54개 실패는 이 플랜 밖이니 늘지만 않게, 문서 검사 셋).

## 검증 뒤 고칠 것 2 (Claude 브라우저 확인, 2차 결과 위에서)

2차의 일곱 가지는 브라우저에서 모두 확인했다. 하나만 남았다.

1. **고르기가 하이드레이션 전에 눌리면 두 칸 다 숨는다.** 느린 폰에서 JS가 붙기 전에 「직접 적기」를 누르면 라디오는 브라우저가 이미 `manual`로 체크하고, React 상태는 `photo`로 시작한다. 그러면 전역 CSS(`.reward-entry:has(input[value="manual"]:checked) .reward-entry-photo { display:none }`)가 사진 칸을 숨기고 `hidden`이 직접 적기 칸을 숨겨 화면이 빈다. 이미 체크된 라디오를 다시 눌러도 `change`가 안 나서 빠져나오지 못한다(로컬에서 재현함). 고칠 것: `features/staff/client/RewardEntry.js`가 마운트할 때(`useEffect`, 한 번) 자기 안의 체크된 `reward_entry` 라디오 값을 읽어(ref로, `document` 전역 검색 말고) 상태와 다르면 맞춘다. 테스트: 그 동기화 판단을 순수 함수로 내보내(`entryModeFrom(checkedValue, current)` 같은) `reward-entry.test.mjs`에서 `"manual"`+`"photo"` → `"manual"`, 값 없음 → 지금 값 유지를 확인한다. 다른 파일은 건드리지 않는다.
