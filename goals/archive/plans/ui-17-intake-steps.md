# ui-17 시트 넣기: 지금 쓰는 시트, 네 단계 한 번에 하나, 기록 접힘, skeleton·경과 초 (P1-6 · P2-4, 2026-12-03)

## 왜

min 승인 D110, `goals/ui-ux-redesign-2026-12-03.md` §3.2·§5(P1-6, P2-4), 프로토타입 `goals/streams/ui-ux-redesign-2026-12-03.html`의 `vIntake`. Google 시트 링크 접수(#119, D108)는 main에 있다. 그 위에서 화면만 바꾼다.

지금 시트 넣기(`product/face/components/IntakeScreen.js`)는 위에서부터 「접수 작업 · 확정됨 기록 1줄: …」 줄, 4단계 표시, 링크 칸, 「마지막으로 가져온 때 …」 줄, 파일 접힘, 「자리 없는 탭 0개」, 「아직 연결 전」, 계산 묶음 제목 셋(빈 칩), 넣어요 버튼이 한꺼번에 보인다. 아래 「접수 작업 자세히 보기」(셸이 그리는 접힘, 안은 `features/intake/JobsPanel.js`)에는 `작업 서버: 보낸 곳 modal · 돌린 곳 modal`, `분류: 자동 제안: …`, `단계: frame → evidence → …`가 처리할 것·알아 둘 것과 섞여 있다. 작업이 도는 동안의 줄은 `지금 단계: evidence · 2분째`처럼 그래프 노드 이름을 보인다.

## 목표 화면

### 배치

`<section id="connect" class="card intake-area …" data-intake-step data-intake-status>` 안:

1. `PageHeader` 그대로(제목 「시트 넣기」, 설명 「구글 시트 링크를 넣으면 탭을 읽어요.」 — 바꾸지 않는다).
2. `#intake-notice`(있을 때만) — 지금처럼.
3. 격자 `.board` 안에 카드 둘, DOM 순서대로:
   - **A. `#intake-source`** (카드)
     - 링크가 있을 때(`sheetLink` 있음): 제목 「지금 쓰는 시트」. 한 줄 「구글 시트 링크 · 마지막으로 가져온 때 {fetchedAtLabel}」 + `lastResult === "unchanged"`면 「 · 바뀐 것 없음」. 주 버튼 `#intake-refetch` 「다시 가져오기」. 그 아래 `<details id="intake-link-fold">`(닫힘) `<summary>다른 시트 링크 넣기</summary>` 안에 지금의 링크 폼(`#intake-link-form`, `#intake-link`, 힌트 「구글 시트 링크를 붙여 넣어요 · 링크가 있는 사람 보기 공유」, 「가져와요」). 이 경우 `#intake-link-state` 줄은 없앤다(카드가 대신).
     - 링크가 없을 때: 제목 「시트 가져오기」. 링크 폼이 펼친 채로 바로 보인다(접힘 없음).
     - 둘 다 마지막에 `<details id="intake-file-fold" open={!linkEnabled}><summary>파일로 올리기</summary>` + 지금의 파일 폼(`#intake-file`, 「올려요」) — 지금 그대로.
   - **B. `#intake-steps`** (카드): `StepIndicator`로 네 단계 「가져오기」「시트 목록」「자리 확인」「넣기」를 세로 아코디언으로. **지금 단계 하나만 본문이 펼쳐진다.** 끝난 단계는 번호 대신 ✓, 아직인 단계는 흐린 글자. 본문은 아래 「단계 본문」.
4. 셸이 그리는 접힘(`features/shell/view.js`)의 summary를 「기록」으로(아래 「파일」 참고). 그 안의 `JobsPanel`이 기술 정보 전부다.

### 지금 단계 (순수 함수 `features/intake/steps.js`)

```js
export const INTAKE_STEPS = ["가져오기", "시트 목록", "자리 확인", "넣기"];
// preview: 로컬 미리보기(지금 IntakeScreen state), job: 셸이 넘기는 접수 작업(db-view 모양),
// sending: 링크/파일을 보내는 중(busy 또는 progress)
export function intakeStep({ preview = null, job = null, sending = false } = {}) // -> 0..3
```

- `preview?.status === "committed"` → 3
- `preview`가 있음 → 2
- `sending` → 1
- `job.status`가 `queued`/`running` → 1
- `job.status === "failed"` → 2
- `job`이 끝남(그 밖) → `splitItems(jobItems(job, {}))`의 `todo`가 있으면 2, 없으면 3
- 그 밖(작업 없음) → 0

`data-intake-step`은 이 값, `data-intake-status`는 `preview?.status || job?.status || "empty"`.

### 단계 본문 (지금 단계만)

- **0 가져오기**: `<div id="intake-empty"><EmptyState>아직 연결 전</EmptyState></div>`, 그리고 `#intake-template` 「기본 틀로 시작해요」(지금 동작 그대로).
- **1 시트 목록** (읽는 중):
  - 파일 조각 전송 중(`progress`): 지금의 `#intake-progress`(진행 막대 + 「보내는 중 … · 다 보낼 때까지 창을 닫지 마세요」).
  - 링크 보내는 중(`sendLink` 대기, 최대 55초): 「시트를 가져오는 중 · {n}초째」 한 줄(`#intake-sending`, 이 브라우저의 시계로 1초마다, `elapsedText` 사용) + `<EmptyState loading lines={3}>불러오는 중</EmptyState>`.
  - 작업이 `queued`/`running`: `JobLine`(아래) — 사람 말 단계 + 경과 초 + 진행 막대, 그 아래 「이 화면을 떠나도 읽기는 계속돼요.」 한 줄과 `<EmptyState loading lines={3}>불러오는 중</EmptyState>`.
- **2 자리 확인**:
  - 로컬 미리보기(`preview`): `#unplaced-count` 「자리 없는 탭 N개」(지금 class 그대로), 탭 목록 `#intake-tabs` **하나**(계산 묶음 제목 셋 `calc-used`/`calc-result`/`calc-unused`는 없앤다. 줄마다 역할 칩 입력/검산/원장/무관은 남긴다). 자리 없는 탭이 먼저, 그다음 원래 순서. **5줄 규칙**(아래). 줄 모양·`TabRow`·`AreaPick`·class(`intake-tab-row`, `intake-area-btn`)는 그대로. 그 아래 `#intake-commit` 「넣어요」(자리 없는 탭이 있으면 disabled — 지금 규칙).
  - 작업(`job`)의 처리할 것: `<section id="intake-todo">` 제목 「처리할 것 N개」, 줄마다 `item.meaning`, `item.where`가 있으면 그 아래 작은 줄, `ItemAction`(지금 JobsPanel의 것을 옮김), `CopyPrompt`(있을 때). `#intake-file`로 가는 upload 행동은 그대로.
  - 실패한 작업(`job.status === "failed"`): 「이 시트를 끝까지 읽지 못했어요.」 + 「다시 해요」 버튼(링크가 있으면 `onRefetch`, 없으면 `href="#intake-file"` 링크) + 「자세한 내용은 아래 기록에 있어요.」. 처리할 것이 있으면 그 목록도.
- **3 넣기** (결과):
  - 로컬 미리보기 확정: `#intake-done` 「넣었어요.」 + 지금의 `#intake-roster`(명단에 넣을 이름, 추가해요/빼요) 그대로.
  - 끝난 작업: 머리 한 줄 = `job.guide?.headline`이 있으면 그것, 없으면 「시트를 넣었어요.」. `job.guide.next_steps`가 있으면 번호 목록(`#intake-next`). **알아 둘 것** `<section id="intake-notes">` 제목 「알아 둘 것」, 줄마다 **문장 하나**: 탭 이름이 있으면 `‘{탭}’ 탭: ` 앞붙임, 그다음 `item.meaning`, 띄고 `item.stateText`(끝이 `.`/`요`로 안 끝나면 `.` 붙임). `·` 구분 메타 줄, 「시트를 저장하며 서비스가 처리한 것이에요…」 묶음 설명 문장은 쓰지 않는다. info 항목에 행동(분배 비율 링크)이 있으면 문장 뒤에 그 링크. 분배 비율이 아직이면(`ratioPending`) 그 문장이 이미 말한다 — 따로 덧붙이지 않는다.
  - 처리할 것·알아 둘 것 목록은 이 화면 본문으로 옮기고 **JobsPanel에서는 뺀다**(두 번 보이지 않게).

`IntakeScreen`은 `ratioApplied`를 모른다(셸이 넘기지 않음). 알아 둘 것은 `jobItems(job, { guild, role, rerunEnabled: linkEnabled, ratioApplied: null })`로 만든다(null이면 lib 문장이 「분배 비율에서 확인해요」로 말함 — 지금 동작과 같다).

### 기록 (`features/intake/JobsPanel.js`)

셸의 `<details>`(summary 「기록」) 안. 기술 정보는 여기만:
- 배지(`jobBadgeText`), `JobList`(최근 작업 — **5줄 규칙**), `#jobs-selected`, `#jobs-runner`(`runnerLine`), 작업이 도는 중이면 지금의 `JobLive`(노드 이름 줄 `#jobs-step` — 여기선 그대로), 검사 통과(`jobs-gates`), `#jobs-decisions`(분류), 「단계: frame → …」, 끝난 것(`#jobs-done`), 「작업 서버가 꺼져 있어…」 문장. 지금 안쪽에 또 있던 `<details>검사와 단계</details>` 접힘은 풀어서 바로 보인다(이미 기록 접힘 안이므로).
- `jobs-open`/`jobs-info`/`jobs-guide`/`jobs-next`/`jobs-open-none`/`jobs-guide-missing`은 JobsPanel에서 뺀다(화면 본문으로 갔다).
- `job`이 없으면 지금처럼 「아직 접수한 시트가 없어요.」 + 목록.

### 사람 말 단계와 경과 초 (`features/intake/live-words.js`, `JobLine.js`, `JobLive.js`)

```js
export const NODE_WORDS = {
  frame: "시트 모양을 보는 중",
  evidence: "탭과 칸을 읽는 중",
  findings: "맞지 않는 칸을 찾는 중",
  options: "탭 자리를 고르는 중",
  structure: "탭 자리를 정리하는 중",
  human_packet: "확인할 것을 모으는 중",
  implement: "화면에 싣는 중",
  judge_result: "결과를 검사하는 중",
  handoff: "마무리하는 중",
};
export const NODE_ORDER = Object.keys(NODE_WORDS); // 9개, ax-agent/check_session.py ORDER와 같은 순서
// status queued -> "작업 서버를 기다리는 중 · 12초째", running -> "{말} · 2분째" (모르는 step/없음 -> "읽는 중")
// 오래 멈춘 단계(isStaleStep)면 뒤에 " — " + STALE_STEP_NOTE. 초는 lib/jobs/db-view.js elapsedText 그대로.
export function plainLiveText({ status, step, seconds }) {}
export function plainClockText({ status, step, startedAt, seen = null, now, initialSeconds = null }) {} // liveClockText와 같은 시계 계산, 말만 plain
export function nodeProgress(step) {} // {value: index+1, max: 9}, 모르면 {value: 0, max: 9}
```

- `JobLive`에 `plain` prop(기본 false). true면 `plainClockText`로 글을 만들고, `data-seconds`(지금 보이는 초, 정수)를 단다. false면 지금 그대로(`liveClockText`).
- `JobLine({ job, guild, role })`은 단계 1 본문의 줄이 된다: `#intake-job-live` `JobLive plain` + `<progress id="intake-job-progress" max={9} value={…}>`(queued면 값 없이 = 막대만 움직이는 모양). 지금의 「접수 작업 · 확정됨 기록 N줄: …」 배지 줄 `#intake-job-line`은 없앤다(단계 표시가 그 일을 한다). 끝난 작업이면 `null`.
- 서버 첫 렌더(시계 없음)에도 `initialSeconds`로 초가 보인다.

### `EmptyState` skeleton (P2-4, `components/ui/EmptyState.js` + 새 `EmptyState.module.css`)

- `EmptyState({ children, loading = false, lines = 3 })`. `loading`이 아니면 출력이 **지금과 바이트까지 같다**(`<p class="sub ui-empty">…</p>`, 다른 기능이 쓴다).
- `loading`이면 `<div class="ui-empty ui-skeleton {css}" aria-busy="true" role="status">` 안에 회색 막대 `lines`개(`<span data-skeleton-line>`, 폭 100%·80%·60% 반복, `--surface-2` 바탕, `--r-ctl`)와 화면 읽기용 숨김 글 `children`. 반짝임 애니메이션은 `@media (prefers-reduced-motion: no-preference)`에서만.

### `StepIndicator` (P2-4, `components/ui/StepIndicator.js` + 새 `StepIndicator.module.css`)

- `StepIndicator({ steps, current, children })`. 각 `<li data-step={i} data-state="done|current|todo">`, 머리 `<span class="ui-step-index">`에 끝난 단계는 「✓」, 아니면 번호. 지금 단계 `li`에 `aria-current="step"`, `class="is-current"`(지금 class 유지).
- `children`이 있으면 지금 단계 `li` 안에만 `<div data-step-open="1">{children}</div>`. 다른 `li`에는 본문 없음. `children`이 없으면 지금처럼 머리만.

### 5줄 규칙 (#125 내 현황과 같은 모양)

목록이 5줄을 넘으면 처음 5줄만 보이고 나머지는 같은 카드 안 `<details class={more}>`의 `<summary>`에 「더 보기 (n)」/열리면 「접기」. JS 없이 열린다. 적용: 단계 2의 탭 목록, 기록의 최근 작업 목록(고른 작업이 숨은 쪽에 있으면 그 details는 `open`). 스타일은 `product/face/features/home/Home.module.css`의 `.more`·`.moreOpen`·`.moreClose` 규칙을 옮긴다(닫힘 `.more:not([open]) { margin-top: auto }`, 열림 `.more[open] > summary { order: 1; margin-top: auto }`, 열린 `.more` 자체에 `margin-top: auto` 없음). JobsPanel용은 새 `features/intake/JobsPanel.module.css`.

### 데스크톱 격자 / 375px (`IntakeScreen.module.css`)

- `.board { display: grid; gap: var(--gap-card); grid-template-columns: minmax(0, 1fr); align-items: stretch; }`.
- `@media (min-width: 1024px)`: `grid-template-columns: repeat(3, minmax(0, 1fr))`, `#intake-source`가 1칸, `#intake-steps`가 2칸. 같은 줄이라 두 카드 위·아래 경계가 같다.
- 두 카드 모두 `display: flex; flex-direction: column; min-width: 0`(테두리 `--line`, `--r-card`, 안쪽 `--pad-card`, 바탕 `--surface`). 카드 바닥 줄(더 보기)은 `margin-top: auto`.
- 375px: 가로 넘침 없음(`min-width: 0`, 링크·탭 이름 `overflow-wrap: anywhere`), 버튼·summary `min-height: var(--touch)`. 이름 말줄임(`ellipsis`, `nowrap`) 금지.
- 색·간격은 기존 토큰만(`--surface`, `--surface-2`, `--line`, `--text-2`, `--accent`, `--ok`, `--space-*`, `--r-card`, `--r-ctl`, `--pad-card`, `--gap-card`, `--touch`).

### 렌더 가능하게

`IntakeScreen`이 `react-dom/server`의 `renderToStaticMarkup`로 그려지게 `useRouter()`를 `JobLive.js`의 `useOptionalRouter()`와 같은 try/catch로 바꾼다(앱 밖에서는 null, `router?.refresh()`). 시험이 화면 전체를 그린다.

## 건드릴 파일

- `product/face/components/IntakeScreen.js`, `product/face/components/IntakeScreen.module.css`
- `product/face/features/intake/JobsPanel.js`, `JobLine.js`, `JobLive.js`, 새 `steps.js`, 새 `live-words.js`, 새 `JobResult.js`(처리할 것·알아 둘 것·실패 본문 — 훅 없는 컴포넌트, IntakeScreen이 씀), 새 `JobsPanel.module.css`, 새 시험 `intake-steps.test.mjs`
- `product/face/components/ui/EmptyState.js`, `StepIndicator.js`, 새 `EmptyState.module.css`, `StepIndicator.module.css`
- `product/face/features/shell/view.js`: **딱 한 곳** — `<summary>접수 작업 자세히 보기</summary>` → `<summary>기록</summary>`, 그 `<details>`에 `id="intake-record"`. 다른 줄은 건드리지 않는다.
- 기존 시험 중 이 화면 모양을 박아 둔 것은 **새 모양에 맞게만** 고친다(뜻은 유지, 단언을 지우지 말고 옮긴다): `lib/intake/sheet-link.test.mjs`(패널 소스 시험), `lib/jobs/intake-line-live.test.mjs`, `lib/small-ui-5-intake-groups.test.mjs`, `lib/jobs/ratio-note.test.mjs`, `lib/jobs/panel-counts.test.mjs`, `lib/jobs/binding-store-failed.test.mjs`, `lib/jobs/running-panel.test.mjs`. 처리할 것·알아 둘 것 단언은 JobsPanel 대신 `JobResult`(또는 IntakeScreen)를 그려서 확인한다.

## 금지

- 라우트(`app/g/[guild]/intake/*`, `sheet-link` 라우트), 작업 서버(`ax-agent/`), SQL, `lib/`의 비시험 파일(`lib/jobs/*.js`, `lib/intake/*.js`, `lib/query.js` 등), `app/globals.css`, `app/layout.js`, 다른 `features/*`(shell/view.js의 위 한 줄 빼고)를 고치지 않는다.
- `product/service/test_next_face.py`를 고치지 않는다(다른 세션 몫).
- `NOTICE_TEXT`·`UNCHANGED_TEXT` 문장과 코드를 바꾸지 않는다. 위에 적은 새 문구 말고 설명 문장을 더하지 않는다.
- 역할 규칙을 바꾸지 않는다: 시트 넣기는 총무만(승인자·구성원은 화면 없음, 라우트 403 그대로).
- 새 npm 의존성 없음.
- 읽지 않는다: `var/`, `*.xlsx`, 스크린샷, `.env*`, 토큰, `product/db/supabase/.temp`.

## 완료 조건 — 새 시험 `product/face/features/intake/intake-steps.test.mjs` (고치기 전 실패)

`register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url)`로 JSX를 읽고 `renderToStaticMarkup`로 그린다. 합성 값만.

1. `kept link shows 지금 쓰는 시트 and folds the link input`: `IntakeScreen`에 `sheetLink: { fetchedAt: "2026-12-03T01:02:03.000Z", lastResult: "unchanged" }` → `#intake-source` 안에 「지금 쓰는 시트」, 「다시 가져오기」, 「바뀐 것 없음」; `id="intake-link"`가 `<details id="intake-link-fold"`(open 없음) 안에 있다. `sheetLink: null` → 「지금 쓰는 시트」 없음, 「시트 가져오기」, `id="intake-link"`가 어떤 `<details` 안에도 없다(파일 접힘보다 앞).
2. `exactly one step is open`: 작업 없음 / `syntheticJob("3")`(running) / queued 작업 / needs_review + 열린 항목 / confirmed(`syntheticJob("2")`) / failed — 각각 `data-step-open="1"`이 정확히 1개, 그 `li`의 `data-step`이 각각 0,1,1,2,3,2. `intakeStep` 단위 단언도 같은 값 + `{ preview: { status: "committed" } }` → 3, `{ preview: {status:"preview"} }` → 2, `{ sending: true }` → 1.
3. `technical words stay in 기록`: running·confirmed·needs_review 작업으로 그린 IntakeScreen의 보이는 글(태그 제거)에 9개 노드 이름(`frame`…`handoff`), `→`, `보낸 곳`, `돌린 곳`, `modal`, `자동 제안`, 작업 id, 12자 이상 16진수 문자열이 없다. 같은 작업(steps에 `frame`…`handoff`)으로 그린 `JobsPanel`에는 `frame → evidence`가 있다. `features/shell/view.js` 소스에 `<summary>기록</summary>`이 있고 「접수 작업 자세히 보기」가 없다.
4. `a running job shows elapsed seconds`: running `step: "evidence", step_seconds: 7` → 「탭과 칸을 읽는 중 · 7초째」, `data-seconds="7"`; `step_seconds: 120` → 「2분째」; queued `queued_seconds: 12` → 「작업 서버를 기다리는 중 · 12초째」; `#intake-job-progress`의 `value="2"`(evidence) `max="9"`. `plainLiveText`에 모르는 step → 「읽는 중」. 그리고 `IntakeScreen` 단계 1 본문에 `aria-busy="true"` skeleton이 있다.
5. `알아 둘 것 are plain sentences`: confirmed 작업에 `policy_unresolved`(applied)와 `missing_tab_ref`(applied, guide.issues에 tab_name 「합성탭」) → `#intake-notes`의 각 `li` 글이 「.」 또는 「요」로 끝나고 ` · `가 없으며 「‘합성탭’ 탭: 」으로 시작하는 줄이 있다. 「시트를 저장하며 서비스가 처리한 것이에요」가 없다. JobsPanel에 `id="jobs-info"`와 `id="jobs-open"`이 없다.
6. `lists over five rows fold under 더 보기`: 미리보기 탭 7개(합성 이름) → `#intake-tabs`에서 details 밖 `intake-tab-row` 5개, 「더 보기 (2)」, 「접기」. `JobsPanel` `list` 7개(첫째 selected) → 「더 보기 (2)」, 그 details에 `open` 없음; 7번째가 selected면 `open` 있음. 5개 이하면 「더 보기」 없음.
7. `skeleton and steps components`: `EmptyState`(loading 없음)의 출력이 `<p class="sub ui-empty">x</p>`와 같다. `loading lines={3}` → `aria-busy="true"`, `data-skeleton-line` 3개, 글 「불러오는 중」 남음. `StepIndicator` current 2 → `data-state` done,done,current,todo, 「✓」 2개, `aria-current="step"` 1개; children 없이 그리면 `data-step-open` 없음.
8. `only the operator gets the intake screen`: `lib/query.js`의 `resolveView({ area: "intake" }, role, frame)`가 approver·member에게 `area !== "intake"`, operator에게 `"intake"`(기존 `lib/intake-area-approver.test.mjs`와 겹치면 member 쪽만 더한다).
9. `css: desktop grid stretches, more sticks to the foot, nothing overflows`: `IntakeScreen.module.css`를 읽어 `@media (min-width: 1024px)` 안 `repeat(3, minmax(0, 1fr))`, `.board`에 `align-items: stretch`, 카드에 `flex-direction: column`, `.more:not([open])`에 `margin-top: auto`, 열린 `.more` 자체 블록에는 `margin-top: auto` 없음, `overflow-wrap: anywhere`, `ellipsis`/`nowrap` 없음.

그리고:
- 기존 시험 전부 통과: `cd product/face && npm test` (지금 749 pass / 0 fail).
- `cd product/face && npm run build` 통과.
- 루트에서 `python3 check/check_pr_docs.py`, `python3 check/relayout.py --check`.
- 문서는 감독이 쓴다 — 이 플랜에서는 코드와 시험만.

## 검증 뒤 고칠 것 (2026-12-03, 감독 브라우저 확인)

지금 구현은 대부분 맞다(시험 758 통과, 빌드 통과, 1280px 두 카드 위·아래 경계 0px 차이, 375px 넘침 없음, 경과 초가 1초마다 바뀜, 승인자·구성원 화면 없음·POST 403). 아래 넷만 고친다. 다른 것은 건드리지 않는다.

1. **전역 `.ui-steps` 규칙이 새어 들어온다.** `app/globals.css`의 `.ui-steps { display: grid; grid-template-columns: repeat(4, …) }`, `.ui-steps li { display:flex; align-items:center; padding; background: var(--surface2) … }`, `.ui-steps li[aria-current="step"] { background: var(--accent-soft); color: var(--accent-ink); font-weight: 600 }`가 `StepIndicator`의 `ol.ui-steps` 안 **모든** `li`에 걸린다. 그래서 (a) 단계 머리와 본문 글이 가운데 정렬이고, (b) 지금 단계 본문 전체가 accent 바탕·굵은 글씨이며, (c) 본문 안의 다른 목록(`#intake-next`, `#intake-notes`, `#intake-todo`의 `li`)이 단계 상자 모양(회색 바탕·안쪽 여백·가로 flex)이 되어 「알아 둘 것」 문장 옆에 「분배 비율에서 정하기」 링크가 좁게 끼어 세 줄로 꺾인다.
   - 고치기: `StepIndicator`의 `ol`에서 `ui-steps` class를 뺀다(전역 규칙이 닿지 않게). 모양은 `StepIndicator.module.css`가 전부 맡는다. `li`의 `is-current` class와 `aria-current="step"`은 남기되, 전역 `li[aria-current="step"]` 규칙도 `ol.ui-steps` 밖이면 닿지 않는지 확인한다(그 규칙은 `.ui-steps li[...]`라 닿지 않는다).
   - 모양: 단계 `li`는 왼쪽 정렬, 세로 flex(머리 → 본문). 끝난/아직 단계: 바탕 `var(--surface-2)`, 모서리 `var(--r-ctl)`, 안쪽 `var(--space-2) var(--space-3)`. 지금 단계: 바탕 `var(--surface)`, 테두리 `1px solid var(--accent)`, 머리 글자만 `color: var(--accent)`·`font-weight: var(--fw-strong)`. 본문은 `font-weight: var(--fw-regular)`, `color: var(--text)`, `text-align: start`.
   - 시험 추가(`intake-steps.test.mjs`): `StepIndicator` 출력의 `ol`에 `ui-steps`가 없다. `StepIndicator.module.css`에 `text-align`이 `center`인 규칙이 없다.
2. **행동 링크는 문장 아래 줄에.** `#intake-notes`·`#intake-todo`의 각 줄은 세로로: 문장(들) → 그 아래 행동 버튼/링크(`justify-self: start`, `min-height: var(--touch)`). 문장 옆에 끼지 않는다.
3. **「더 보기」를 펼친 뒤 줄 간격.** 1280px, 탭 7개(모두 자리 없음)에서 「더 보기 (2)」를 누르면 줄 위치가 410·528·646·764·882·**1008**·1126px — 5번째와 6번째 사이만 8px 더 넓다. 펼친 줄이 다른 줄과 같은 간격으로 이어지게 한다(열린 `.more`의 `padding-top`/`margin`·펼친 `ul`의 `margin`을 0으로, 펼친 `ul`의 `gap`은 위 목록과 같게). #125 `Home.module.css`의 「검증 뒤 고칠 것 2」와 같은 문제다. 기록의 최근 작업 목록(`JobsPanel.module.css`)도 같게.
   - 시험 추가: CSS에서 열린 `.more`에 `padding-top: 0`이 있고, 펼친 목록과 위 목록의 `gap` 값이 같다.
4. **`sending`은 시트를 보낼 때만.** 지금 `const sending = Boolean(busy || progress)`라서 「기본 틀로 시작해요」(template)나 명단 추가/빼기, 자리 바꾸기가 `busy`를 켜면 단계가 잠깐 「시트 목록」(1)으로 바뀐다. 링크 보내기(`sendLink`)와 파일 보내기(`sendChunked`와 그 한 번 요청 대체 `send(form)` 경로)에서만 켜지는 따로 된 상태(예: `sendKind`: `null | "link" | "file"`)로 `intakeStep`의 `sending`을 정한다. `busy`는 버튼 disabled에만 쓴다.
   - 시험 추가: `intakeStep`은 그대로지만, IntakeScreen 소스에서 `intakeStep({` 호출의 `sending`이 `busy`에서 오지 않는지(예: 소스에 `sending = Boolean(busy` 가 없다) 확인.

그리고 다시: `cd product/face && npm test && npm run build`, 루트에서 `python3 check/check_pr_docs.py`, `python3 check/relayout.py --check`.
